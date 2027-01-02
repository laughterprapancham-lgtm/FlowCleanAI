"""Fast automatic Flow/Gemini sparkle cleanup with conservative validation.
Only intended for media the user owns or is authorised to edit.
"""
import os
import subprocess
import cv2
import numpy as np
import imageio_ffmpeg

def _candidate(frame, width, height):
    # The supplied Flow sparkle is a translucent grey mark, not pure white.
    # Detect it by its compact near-square silhouette in the known lower-right zone.
    tx, ty = width * 0.835, height * 0.905
    half_w, half_h = width * 0.095, height * 0.085
    x0, x1 = max(0, int(tx-half_w)), min(width, int(tx+half_w))
    y0, y1 = max(0, int(ty-half_h)), min(height, int(ty+half_h))
    roi = frame[y0:y1, x0:x1]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    # On the supplied clip the translucent logo peaks around grey 90;
    # the previous threshold of 190 made detection impossible.
    binary = cv2.inRange(gray, 55, 255)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((2,2),np.uint8))
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        area = cv2.contourArea(c)
        cx, cy = x0+x+w/2, y0+y+h/2
        dist = ((cx-tx)/width)**2 + ((cy-ty)/height)**2
        ratio = w / max(1, h)
        # Reject broad scene highlights; the Flow sparkle is a compact near-square mark.
        if not (20 <= w <= 90 and 20 <= h <= 90 and 350 <= area <= 2500):
            continue
        if not (0.65 <= ratio <= 1.35 and dist < 0.0005):
            continue
        score = dist + abs(ratio-1.0)*0.0001
        if best is None or score < best[0]:
            best = (score, (x0+x, y0+y, x0+x+w, y0+y+h))
    return best[1] if best else None

def clean_video_auto(input_video, output_video, progress_callback=None):
    # Avoid CPU oversubscription on small free Render instances.
    cv2.setNumThreads(1)
    cap = cv2.VideoCapture(input_video)
    if not cap.isOpened():
        raise ValueError("Video could not be opened. Try a standard H.264 MP4.")
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not fps or fps <= 0 or width < 2 or height < 2 or count < 1:
        cap.release()
        raise ValueError("Unsupported or incomplete video metadata.")
    if count/fps > 120:
        cap.release()
        raise ValueError("Video exceeds the 120-second limit.")

    # Fewer evenly spaced samples reduce seek/analysis overhead.
    samples = min(12, count)
    boxes = []
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(count-1, round(i*(count-1)/max(1,samples-1))))
        ok, frame = cap.read()
        if ok:
            box = _candidate(frame, width, height)
            if box:
                boxes.append(box)
    if len(boxes) < max(3, round(samples*0.22)):
        cap.release()
        raise ValueError("Could not confidently match the Flow/Gemini sparkle in the expected corner. No output was created.")

    b = np.median(np.array(boxes,dtype=np.float32),axis=0)
    # Use the actual sparkle silhouette instead of a solid rectangle.
    # This keeps most nearby fabric pixels untouched and reduces visible patching.
    anchor_x = int((b[0]+b[2])/2)
    anchor_y = int((b[1]+b[3])/2)
    # A wider context window gives optical flow enough real fabric/background
    # structure to align clean pixels into the watermark region.
    roi_pad_x = max(72, round(width*0.10))
    roi_pad_y = max(82, round(height*0.065))
    cl, ct = max(0,anchor_x-roi_pad_x), max(0,anchor_y-roi_pad_y)
    cr, cb = min(width,anchor_x+roi_pad_x), min(height,anchor_y+roi_pad_y)
    context = max(18, round(min(width,height)*0.025))

    def build_frame_mask(frame):
        roi = frame[ct:cb,cl:cr]
        gray = cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY)
        binary = cv2.inRange(gray,55,255)
        binary = cv2.morphologyEx(binary,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
        contours,_ = cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        mask = np.zeros((cb-ct,cr-cl),np.uint8)
        for contour in contours:
            x,y,cw,ch = cv2.boundingRect(contour)
            area = cv2.contourArea(contour)
            cx,cy = cl+x+cw/2,ct+y+ch/2
            # Main four-point sparkle: retain its irregular contour, not its box.
            if 250 <= area <= 3000 and abs(cx-anchor_x) <= 14 and abs(cy-anchor_y) <= 16:
                cv2.drawContours(mask,[contour],-1,255,-1)
            # Optional small droplet immediately above the sparkle.
            elif 8 <= area < 250 and abs(cx-anchor_x) <= 9 and anchor_y-34 <= cy < anchor_y-12:
                cv2.drawContours(mask,[contour],-1,255,-1)
        # Expand just beyond the translucent edge to avoid a faint logo outline.
        mask = cv2.dilate(mask,np.ones((7,7),np.uint8),iterations=1)
        return mask

    temp = output_video + ".silent.mp4"
    writer = cv2.VideoWriter(temp,cv2.VideoWriter_fourcc(*"mp4v"),fps,(width,height))
    if not writer.isOpened():
        cap.release()
        raise RuntimeError("Could not initialise video encoder.")

    def clean_crop(frame):
        crop = frame[ct:cb,cl:cr].copy()
        mask = build_frame_mask(frame)
        if cv2.countNonZero(mask) == 0:
            mask = np.zeros((cb-ct,cr-cl),np.uint8)
            lx = max(0,int(b[0])-cl-3); rx = min(cr-cl,int(b[2])-cl+3)
            ty = max(0,int(b[1])-ct-3); by = min(cb-ct,int(b[3])-ct+3)
            mask[ty:by,lx:rx] = 255
        # Blend two inpainters: Telea keeps local gradients, while
        # Navier-Stokes often continues dark fabric/background structure.
        # This reduces the smooth "sticker patch" left by Telea alone.
        telea = cv2.inpaint(crop,mask,3,cv2.INPAINT_TELEA)
        ns = cv2.inpaint(crop,mask,5,cv2.INPAINT_NS)
        repaired = cv2.addWeighted(telea,0.38,ns,0.62,0.0)
        # Feather the repair boundary without restoring logo pixels in its centre.
        alpha = cv2.GaussianBlur(mask,(9,9),2.2).astype(np.float32)/255.0
        alpha = np.clip(alpha,0.0,1.0)[...,None]
        repaired = np.clip(crop.astype(np.float32)*(1.0-alpha) +
                           repaired.astype(np.float32)*alpha,0,255).astype(np.uint8)
        return crop, mask, repaired

    def temporal_refine(current_original, current_repaired, current_mask, frame_index, donor_cap):
        # Reconstruct the logo area from several clean frames on both sides.
        # Multiple temporal donors reduce the chance of copying a moving object
        # or a single bad optical-flow estimate into the repair.
        offsets = (-3, 3)
        current_crop = current_original[ct:cb,cl:cr]
        cur_gray = cv2.cvtColor(current_crop,cv2.COLOR_BGR2GRAY)
        h,w = cur_gray.shape
        gx,gy = np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32))
        candidates = []
        valid_masks = []
        for offset in offsets:
            donor_index = frame_index + offset
            if donor_index < 0 or donor_index >= count:
                continue
            donor_cap.set(cv2.CAP_PROP_POS_FRAMES,donor_index)
            ok_donor, donor = donor_cap.read()
            if not ok_donor:
                continue
            donor_crop = donor[ct:cb,cl:cr].copy()
            donor_mask = build_frame_mask(donor)
            donor_gray = cv2.cvtColor(donor_crop,cv2.COLOR_BGR2GRAY)
            flow = cv2.calcOpticalFlowFarneback(
                cur_gray,donor_gray,None,0.5,2,13,2,5,1.1,0
            )
            map_x = gx + flow[:,:,0]
            map_y = gy + flow[:,:,1]
            aligned = cv2.remap(donor_crop,map_x,map_y,cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_REFLECT)
            source_mask = cv2.remap(donor_mask,map_x,map_y,cv2.INTER_NEAREST,
                                    borderMode=cv2.BORDER_CONSTANT,borderValue=255)
            candidates.append(aligned.astype(np.float32))
            valid_masks.append(source_mask == 0)
        if not candidates or cv2.countNonZero(current_mask) == 0:
            return current_repaired
        stack = np.stack(candidates,axis=0)
        valid_stack = np.stack(valid_masks,axis=0)
        refined = current_repaired.copy()
        # Vectorized donor selection avoids a Python loop over every watermark
        # pixel on every frame (a major CPU bottleneck on the free Render tier).
        if len(candidates) >= 2:
            both = valid_stack[0] & valid_stack[1]
            only_first = valid_stack[0] & ~valid_stack[1]
            only_second = valid_stack[1] & ~valid_stack[0]
            temporal = np.zeros_like(current_repaired)
            temporal[both] = ((stack[0][both] + stack[1][both]) * 0.5).astype(np.uint8)
            temporal[only_first] = stack[0][only_first].astype(np.uint8)
            temporal[only_second] = stack[1][only_second].astype(np.uint8)
            has_sample = both | only_first | only_second
        else:
            has_sample = valid_stack[0]
            temporal = stack[0].astype(np.uint8)
        use = (current_mask > 0) & has_sample
        refined[use] = temporal[use]
        # Blend the recovered temporal texture with the inpainted fallback only
        # at the repair boundary. Keep the centre driven by clean donor pixels.
        alpha = cv2.GaussianBlur(current_mask,(5,5),1.1).astype(np.float32)/255.0
        alpha = np.clip(alpha,0.0,1.0)[...,None]
        return np.clip(current_repaired.astype(np.float32)*(1.0-alpha) +
                       refined.astype(np.float32)*alpha,0,255).astype(np.uint8)

    processed = 0
    cap.set(cv2.CAP_PROP_POS_FRAMES,0)
    ok, current = cap.read()
    ok_next, next_frame = cap.read()
    previous = None
    donor_cap = cv2.VideoCapture(input_video)
    if not donor_cap.isOpened():
        cap.release()
        writer.release()
        raise RuntimeError("Could not open video for temporal texture recovery.")
    try:
        while ok:
            current_original = current.copy()
            crop, frame_mask, repaired_crop = clean_crop(current)
            repaired_crop = temporal_refine(current_original,repaired_crop,frame_mask,processed,donor_cap)
            current[ct:cb,cl:cr] = repaired_crop
            writer.write(current)
            processed += 1
            if progress_callback and (processed % max(1,count//40) == 0 or processed == count):
                progress_callback(8+int(78*processed/max(1,count)),f"Temporal repair: {processed}/{count} frames")
            previous = current_original
            current = next_frame
            ok = ok_next
            if ok:
                ok_next, next_frame = cap.read()
            else:
                ok_next = False
    finally:
        cap.release()
        donor_cap.release()
        writer.release()

    if processed < 1 or not os.path.exists(temp) or os.path.getsize(temp) < 1000:
        raise RuntimeError("No video frames were exported.")
    if progress_callback:
        progress_callback(90,"Finalising MP4 and retaining original audio…")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ffmpeg,"-y","-i",temp,"-i",input_video,
           "-map","0:v:0","-map","1:a:0?",
           "-c:v","libx264","-preset","ultrafast","-tune","fastdecode",
           "-crf","19","-pix_fmt","yuv420p","-threads","1",
           "-c:a","copy","-shortest","-movflags","+faststart",output_video]
    try:
        result = subprocess.run(cmd,capture_output=True,text=True,timeout=240)
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass
    if result.returncode or not os.path.exists(output_video) or os.path.getsize(output_video) < 1000:
        raise RuntimeError("MP4 export failed: "+(result.stderr or "unknown FFmpeg error")[-900:])

    # FFmpeg's successful exit plus a non-empty MP4 is sufficient here.
    # A second full decode doubled server work and made the service feel slower.
    if progress_callback:
        progress_callback(100,"Export ready.")
    return output_video
