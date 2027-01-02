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
    # The Flow logo has two visible parts: a small upper droplet and a
    # larger four-point sparkle below it. The detector often locks onto the
    # lower diamond, so extend the repair mask upward to cover the full mark.
    pad_x = max(12, round(min(width,height)*0.018))
    pad_top = max(28, round(min(width,height)*0.035))
    pad_bottom = max(12, round(min(width,height)*0.016))
    l = max(0,int(b[0])-pad_x)
    t = max(0,int(b[1])-pad_top)
    r = min(width,int(b[2])+pad_x)
    bot = min(height,int(b[3])+pad_bottom)

    # Inpaint only a small crop around the complete watermark, not the full frame.
    context = max(18, pad_x*2)
    cl, ct = max(0,l-context), max(0,t-context)
    cr, cb = min(width,r+context), min(height,bot+context)
    crop_mask = np.zeros((cb-ct,cr-cl),np.uint8)
    crop_mask[t-ct:bot-ct,l-cl:r-cl] = 255

    temp = output_video + ".silent.mp4"
    writer = cv2.VideoWriter(temp,cv2.VideoWriter_fourcc(*"mp4v"),fps,(width,height))
    if not writer.isOpened():
        cap.release()
        raise RuntimeError("Could not initialise video encoder.")

    processed = 0
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES,0)
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            crop = frame[ct:cb,cl:cr]
            repaired_crop = cv2.inpaint(crop,crop_mask,3,cv2.INPAINT_TELEA)
            frame[ct:cb,cl:cr] = repaired_crop
            writer.write(frame)
            processed += 1
            if progress_callback and (processed % max(1,count//40) == 0 or processed == count):
                progress_callback(8+int(78*processed/max(1,count)),f"Fast repair: {processed}/{count} frames")
    finally:
        cap.release()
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
