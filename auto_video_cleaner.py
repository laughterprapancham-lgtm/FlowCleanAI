"""Automatic Flow/Gemini sparkle cleanup with conservative corner validation.
Only intended for media the user owns or is authorised to edit.
"""
import os, subprocess
import cv2
import numpy as np
import imageio_ffmpeg

def _candidate(frame, width, height):
    # Flow sparkle reference is near the lower-right in the supplied portrait sample.
    tx, ty = width * 0.835, height * 0.905
    half_w, half_h = width * 0.095, height * 0.085
    x0, x1 = max(0,int(tx-half_w)), min(width,int(tx+half_w))
    y0, y1 = max(0,int(ty-half_h)), min(height,int(ty+half_h))
    roi=frame[y0:y1,x0:x1]
    hsv=cv2.cvtColor(roi,cv2.COLOR_BGR2HSV)
    # White / pale sparkle only; avoid broad bright-scene removal.
    binary=cv2.inRange(hsv,np.array([0,0,190],np.uint8),np.array([180,100,255],np.uint8))
    binary=cv2.morphologyEx(binary,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
    contours,_=cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    best=None
    for c in contours:
        x,y,w,h=cv2.boundingRect(c); area=cv2.contourArea(c)
        if not (5 <= area <= max(500,width*height*0.000035)): continue
        cx,cy=x0+x+w/2,y0+y+h/2
        dist=((cx-tx)/width)**2+((cy-ty)/height)**2
        if dist > 0.0018: continue
        score=dist + abs((w/max(1,h))-1.0)*0.0002
        if best is None or score<best[0]: best=(score,(x0+x,y0+y,x0+x+w,y0+y+h))
    return best[1] if best else None

def clean_video_auto(input_video, output_video, progress_callback=None):
    cap=cv2.VideoCapture(input_video)
    if not cap.isOpened(): raise ValueError("Video could not be opened. Try a standard H.264 MP4.")
    fps=cap.get(cv2.CAP_PROP_FPS); width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)); count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not fps or fps<=0 or width<2 or height<2 or count<1:
        cap.release(); raise ValueError("Unsupported or incomplete video metadata.")
    if count/fps>120:
        cap.release(); raise ValueError("Video exceeds the 120-second limit.")
    # Analyse distributed samples first; require repeated evidence before editing.
    samples=min(18,count); boxes=[]
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(count-1, round(i*(count-1)/max(1,samples-1))))
        ok,frame=cap.read()
        if ok:
            box=_candidate(frame,width,height)
            if box: boxes.append(box)
    if len(boxes)<max(3,round(samples*0.22)):
        cap.release(); raise ValueError("Could not confidently match the Flow/Gemini sparkle in the expected corner. No output was created.")
    # Robust median geometry prevents unrelated highlights from moving the repair mask.
    b=np.median(np.array(boxes,dtype=np.float32),axis=0)
    pad=max(5,round(min(width,height)*0.006))
    l=max(0,int(b[0])-pad); t=max(0,int(b[1])-pad); r=min(width,int(b[2])+pad); bot=min(height,int(b[3])+pad)
    mask=np.zeros((height,width),np.uint8); mask[t:bot,l:r]=255
    temp=output_video+".silent.mp4"
    writer=cv2.VideoWriter(temp,cv2.VideoWriter_fourcc(*"mp4v"),fps,(width,height))
    if not writer.isOpened():
        cap.release(); raise RuntimeError("Could not initialise video encoder.")
    processed=0
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES,0)
        while True:
            ok,frame=cap.read()
            if not ok: break
            repaired=cv2.inpaint(frame,mask,3,cv2.INPAINT_TELEA)
            writer.write(repaired); processed+=1
            if progress_callback and (processed%max(1,count//50)==0 or processed==count):
                progress_callback(8+int(78*processed/max(1,count)),f"Repairing frames: {processed}/{count}")
    finally:
        cap.release(); writer.release()
    if processed<1 or not os.path.exists(temp) or os.path.getsize(temp)<1000:
        raise RuntimeError("No video frames were exported.")
    if progress_callback: progress_callback(90,"Restoring original audio and finalising MP4…")
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    cmd=[ffmpeg,"-y","-i",temp,"-i",input_video,"-map","0:v:0","-map","1:a:0?","-c:v","libx264","-preset","ultrafast","-crf","18","-pix_fmt","yuv420p","-c:a","copy","-shortest","-movflags","+faststart",output_video]
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
    try: os.remove(temp)
    except OSError: pass
    if result.returncode or not os.path.exists(output_video) or os.path.getsize(output_video)<1000:
        raise RuntimeError("MP4 export failed: "+(result.stderr or "unknown FFmpeg error")[-900:])
    if progress_callback: progress_callback(98,"Checking exported video…")
    check=subprocess.run([ffmpeg,"-v","error","-i",output_video,"-f","null","-"],capture_output=True,text=True,timeout=60)
    if check.returncode: raise RuntimeError("Export validation failed: "+(check.stderr or "")[-500:])
    return output_video
