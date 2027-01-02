import os
import tempfile
import subprocess
from io import BytesIO

import cv2
import numpy as np
import imageio_ffmpeg
from flask import Flask, request, send_file, render_template_string
from PIL import Image, ImageOps

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 120 * 1024 * 1024

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>FlowCleanAI — Image & Video Repair</title>
<style>
:root{color-scheme:dark;--bg:#0b1020;--card:#171f35;--line:#34405e;--purple:#8065ff;--muted:#aab5ce}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#f7f8ff;font:16px/1.45 system-ui,Arial;padding:18px}
main{max-width:900px;margin:auto}.brand{font-size:27px;font-weight:850;letter-spacing:-.7px;margin:8px 0}.sub{color:var(--muted);margin:0 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;margin:14px 0}
.tabs{display:flex;gap:8px;flex-wrap:wrap}.tab,button{border:0;border-radius:11px;background:var(--purple);color:white;padding:13px 16px;font-weight:700;font-size:15px}
.tab{background:#27314d}.tab.active{background:var(--purple)}button:disabled{opacity:.45}
label{display:block;margin:14px 0 7px;font-weight:650}input,select{max-width:100%;accent-color:var(--purple)}input[type=file]{width:100%;padding:10px;background:#10182a;border:1px solid var(--line);border-radius:10px}
input[type=range]{width:100%}.preview{position:relative;margin:14px auto;max-width:100%;background:#080b13;border-radius:12px;overflow:hidden}
canvas{display:block;width:100%;height:auto;touch-action:none}.video-wrap{position:relative;width:100%}video{display:block;width:100%;max-height:62vh;background:#000}
#overlay{position:absolute;inset:0;width:100%;height:100%;touch-action:none}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.row>*{flex:1}.muted{color:var(--muted);font-size:14px}.status{padding:12px;border-radius:10px;background:#10182a;margin-top:14px;white-space:pre-wrap}
.hidden{display:none!important}.warn{color:#ffd58b}.success{color:#8ff0bd}.actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:14px}.actions button{flex:1;min-width:135px}
small{color:var(--muted)}h2{margin:0 0 6px}.pill{display:inline-block;border:1px solid var(--line);padding:3px 8px;border-radius:99px;color:#cbd4e8;font-size:12px}
</style></head><body><main>
<div class="brand">✦ FlowCleanAI</div><p class="sub">Repair images and videos you own or are authorised to edit.</p>
<div class="card"><div class="tabs"><button class="tab active" id="imageTab">IMAGE REPAIR</button><button class="tab" id="videoTab">VIDEO REPAIR</button></div></div>

<section id="imagePanel" class="card">
<h2>Smart image inpainting</h2><p class="muted">Choose an image, paint over the unwanted mark, preview the repair and download PNG.</p>
<label>Choose image</label><input id="imageFile" type="file" accept="image/*">
<div class="row"><div><label>Brush size: <output id="brushValue">24</output> px</label><input id="brush" type="range" min="4" max="120" value="24"></div><div><label>Repair radius: <output id="radiusValue">5</output></label><input id="radius" type="range" min="1" max="15" value="5"></div></div>
<label>Inpainting method</label><select id="method"><option value="telea">Telea (recommended)</option><option value="ns">Navier–Stokes</option></select>
<div class="preview"><canvas id="imageCanvas"></canvas></div>
<div class="actions"><button id="undoImage">Undo</button><button id="clearImage">Clear mask</button><button id="repairImage">Repair image</button><button id="downloadImage">Download PNG</button></div>
<div class="status" id="imageStatus">Choose an image to begin.</div>
</section>

<section id="videoPanel" class="card hidden">
<h2>Video watermark / object repair</h2>
<p class="muted">Upload your video. FlowCleanAI scans every frame for the supplied Gemini / Flow sparkle reference and repairs the detected mark automatically. No drawing or manual box selection.</p>
<label>Choose video (MP4 recommended)</label><input id="videoFile" type="file" accept="video/mp4,video/*">
<div class="preview"><video id="videoPreview" controls playsinline></video></div>
<div class="actions"><button id="repairVideo">AUTO SCAN & CLEAN VIDEO</button></div>
<div class="status" id="videoStatus">Choose a video, then tap Auto Scan & Clean.</div>
<p class="muted">Reference-based automatic detection · Original audio retained where supported · 120-second / 120-MB free-service limit. Only process media you own or are authorised to edit.</p>
</section>
<footer class="muted">Local preview controls · Server-side processing · Never overwrite your original file.</footer>
</main>
<script>
const $=id=>document.getElementById(id);
$("imageTab").onclick=()=>{ $("imagePanel").classList.remove("hidden");$("videoPanel").classList.add("hidden");$("imageTab").classList.add("active");$("videoTab").classList.remove("active")};
$("videoTab").onclick=()=>{ $("videoPanel").classList.remove("hidden");$("imagePanel").classList.add("hidden");$("videoTab").classList.add("active");$("imageTab").classList.remove("active")};

// Image editor
const ic=$("imageCanvas"),ix=ic.getContext("2d"),mask=document.createElement("canvas"),mx=mask.getContext("2d");
let sourceImage=null, repairedUrl=null, imageStrokes=[], drawing=false, lastPoint=null, currentStroke=null;
$("brush").oninput=()=> $("brushValue").value=$("brush").value;
$("radius").oninput=()=> $("radiusValue").value=$("radius").value;
function drawImageStage(){if(!sourceImage)return;ix.clearRect(0,0,ic.width,ic.height);if(repairedUrl){let im=new Image();im.onload=()=>ix.drawImage(im,0,0);im.src=repairedUrl}else ix.drawImage(sourceImage,0,0);ix.save();ix.globalAlpha=.42;ix.drawImage(mask,0,0);ix.restore()}
function imagePoint(e){const r=ic.getBoundingClientRect();return [(e.clientX-r.left)*ic.width/r.width,(e.clientY-r.top)*ic.height/r.height]}
function dab(a,b){mx.strokeStyle="white";mx.fillStyle="white";mx.lineWidth=+$("brush").value;mx.lineCap="round";mx.beginPath();mx.moveTo(...a);mx.lineTo(...b);mx.stroke();mx.beginPath();mx.arc(...b,+$("brush").value/2,0,Math.PI*2);mx.fill()}
ic.onpointerdown=e=>{if(!sourceImage)return;drawing=true;lastPoint=imagePoint(e);currentStroke={points:[lastPoint],size:+$("brush").value};ic.setPointerCapture(e.pointerId);dab(lastPoint,lastPoint)};
ic.onpointermove=e=>{if(!drawing)return;let p=imagePoint(e);dab(lastPoint,p);lastPoint=p;currentStroke.points.push(p);drawImageStage()};
ic.onpointerup=ic.onpointercancel=()=>{if(drawing){drawing=false;if(currentStroke)imageStrokes.push(currentStroke);currentStroke=null;repairedUrl=null;drawImageStage()}};
$("imageFile").onchange=()=>{let f=$("imageFile").files[0];if(!f)return;let im=new Image();im.onload=()=>{sourceImage=im;repairedUrl=null;ic.width=mask.width=im.naturalWidth;ic.height=mask.height=im.naturalHeight;mx.clearRect(0,0,mask.width,mask.height);imageStrokes=[];drawImageStage();$("imageStatus").textContent="Paint over the unwanted mark."};im.src=URL.createObjectURL(f)};
function rebuildImageMask(){if(!sourceImage)return;mx.clearRect(0,0,mask.width,mask.height);for(const stroke of imageStrokes){mx.strokeStyle="white";mx.fillStyle="white";mx.lineWidth=stroke.size;mx.lineCap="round";mx.lineJoin="round";mx.beginPath();stroke.points.forEach((p,i)=>i?mx.lineTo(p[0],p[1]):mx.moveTo(p[0],p[1]));mx.stroke();if(stroke.points.length){mx.beginPath();mx.arc(stroke.points[0][0],stroke.points[0][1],stroke.size/2,0,Math.PI*2);mx.fill()}}repairedUrl=null;drawImageStage()}
$("undoImage").onclick=()=>{imageStrokes.pop();rebuildImageMask()};
$("clearImage").onclick=()=>{imageStrokes=[];rebuildImageMask()};
$("repairImage").onclick=async()=>{if(!sourceImage)return;try{$("imageStatus").textContent="Repairing image…";let fd=new FormData();fd.append("image",$("imageFile").files[0]);fd.append("mask",await new Promise(ok=>mask.toBlob(ok,"image/png")));fd.append("method",$("method").value);fd.append("radius",$("radius").value);let res=await fetch("/inpaint",{method:"POST",body:fd});if(!res.ok)throw Error(await res.text());repairedUrl=URL.createObjectURL(await res.blob());drawImageStage();$("imageStatus").textContent="Repair preview ready. Download the PNG to save."}catch(e){$("imageStatus").textContent="Repair failed: "+e.message}};
$("downloadImage").onclick=()=>{if(!repairedUrl){$("imageStatus").textContent="Run Repair image first.";return}let a=document.createElement("a");a.href=repairedUrl;a.download="flowclean_repaired.png";a.click()};

// Automatic reference-based Flow sparkle scan
const video=$("videoPreview");let videoUrl=null;
$("videoFile").onchange=()=>{const f=$("videoFile").files[0];if(!f)return;if(videoUrl)URL.revokeObjectURL(videoUrl);videoUrl=URL.createObjectURL(f);video.src=videoUrl;$("videoStatus").textContent="Video loaded. Tap AUTO SCAN & CLEAN VIDEO."};
$("repairVideo").onclick=async()=>{const f=$("videoFile").files[0];if(!f){$("videoStatus").textContent="Choose a video first.";return}
const btn=$("repairVideo");btn.disabled=true;btn.textContent="PROCESSING…";
try{
 const fd=new FormData();fd.append("video",f);
 $("videoStatus").textContent="Uploading video securely…";
 const res=await fetch("/auto-clean-video",{method:"POST",body:fd});
 if(!res.ok)throw Error((await res.text())||("HTTP "+res.status));
 const job=await res.json();if(!job.job_id)throw Error("Server did not return a processing job.");
 let done=false;
 while(!done){
  await new Promise(r=>setTimeout(r,900));
  const s=await fetch("/video-job/"+encodeURIComponent(job.job_id));
  if(!s.ok)throw Error("Could not read processing status (HTTP "+s.status+").");
  const state=await s.json();
  $("videoStatus").textContent=state.message+"\n"+state.progress+"%";
  if(state.status==="failed")throw Error(state.error||"Processing failed.");
  if(state.status==="complete"){
   done=true;
   const file=await fetch("/video-job/"+encodeURIComponent(job.job_id)+"/download");
   if(!file.ok)throw Error("Export is ready but download failed.");
   const url=URL.createObjectURL(await file.blob());const a=document.createElement("a");a.href=url;a.download="flowclean_auto_repaired.mp4";a.click();
   $("videoStatus").textContent="Cleaning complete. MP4 download started. Check video and audio before publishing.";
  }
 }
}catch(e){$("videoStatus").textContent="Cleaning failed: "+e.message}
finally{btn.disabled=false;btn.textContent="AUTO SCAN & CLEAN VIDEO"}
};
</script></body></html>"""


@app.get("/")
def home():
    return render_template_string(PAGE)


@app.get("/health")
def health():
    return {"status": "ok", "service": "FlowCleanAI"}


@app.post("/inpaint")
def inpaint():
    image_file = request.files.get("image")
    mask_file = request.files.get("mask")
    if not image_file or not mask_file:
        return "Image and painted mask are required.", 400
    try:
        image = ImageOps.exif_transpose(Image.open(image_file)).convert("RGB")
        mask_image = Image.open(mask_file).convert("L")
        if mask_image.size != image.size:
            mask_image = mask_image.resize(image.size, Image.Resampling.NEAREST)
        source = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        mask = np.where(np.array(mask_image) > 10, 255, 0).astype(np.uint8)
        if not np.any(mask):
            return "Paint an area before repairing.", 400
        method = cv2.INPAINT_NS if request.form.get("method") == "ns" else cv2.INPAINT_TELEA
        radius = max(1, min(15, int(request.form.get("radius", 5))))
        output = cv2.cvtColor(cv2.inpaint(source, mask, radius, method), cv2.COLOR_BGR2RGB)
        buffer = BytesIO()
        Image.fromarray(output).save(buffer, "PNG")
        buffer.seek(0)
        return send_file(buffer, mimetype="image/png", download_name="flowclean_repaired.png")
    except Exception as exc:
        return f"Could not repair image: {exc}", 400


@app.post("/clean-video")
def clean_video():
    video_file = request.files.get("video")
    if not video_file or not video_file.filename:
        return "Choose a video file.", 400
    try:
        x = float(request.form.get("x", "nan"))
        y = float(request.form.get("y", "nan"))
        w = float(request.form.get("w", "nan"))
        h = float(request.form.get("h", "nan"))
        radius = max(2, min(12, int(request.form.get("radius", 5))))
        if not all(np.isfinite(v) and 0 <= v <= 1 for v in (x, y, w, h)) or w <= 0 or h <= 0 or x + w > 1.001 or y + h > 1.001:
            return "Invalid repair rectangle. Select the watermark area again.", 400

        with tempfile.TemporaryDirectory() as tmp:
            input_path = os.path.join(tmp, "source_upload")
            silent_path = os.path.join(tmp, "repaired_silent.mp4")
            output_path = os.path.join(tmp, "flowclean_repaired.mp4")
            video_file.save(input_path)
            if os.path.getsize(input_path) > 120 * 1024 * 1024:
                return "Video exceeds the 120 MB upload limit.", 413

            cap = cv2.VideoCapture(input_path)
            if not cap.isOpened():
                return "Could not open this video. Try a standard MP4 (H.264).", 400
            fps = cap.get(cv2.CAP_PROP_FPS)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = frame_count / fps if fps and fps > 0 else 0
            if width < 2 or height < 2 or not fps or fps <= 0 or frame_count <= 0:
                cap.release()
                return "Video metadata is unsupported or incomplete.", 400
            if duration > 120:
                cap.release()
                return "Video is longer than the 120-second free-service limit.", 413

            left = max(0, min(width - 1, int(round(x * width))))
            top = max(0, min(height - 1, int(round(y * height))))
            right = max(left + 1, min(width, int(round((x + w) * width))))
            bottom = max(top + 1, min(height, int(round((y + h) * height))))
            mask = np.zeros((height, width), dtype=np.uint8)
            mask[top:bottom, left:right] = 255
            writer = cv2.VideoWriter(silent_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
            if not writer.isOpened():
                cap.release()
                return "Could not initialise the video encoder on this server.", 500

            processed = 0
            try:
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    repaired = cv2.inpaint(frame, mask, radius, cv2.INPAINT_TELEA)
                    writer.write(repaired)
                    processed += 1
            finally:
                cap.release()
                writer.release()

            if processed == 0 or not os.path.exists(silent_path) or os.path.getsize(silent_path) == 0:
                return "No video frames could be processed.", 500

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            command = [
                ffmpeg, "-y", "-i", silent_path, "-i", input_path,
                "-map", "0:v:0", "-map", "1:a:0?",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                "-shortest", "-movflags", "+faststart", output_path
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=240)
            if result.returncode != 0 or not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
                detail = (result.stderr or "Unknown FFmpeg error")[-1600:]
                return "Video export failed: " + detail, 500

            with open(output_path, "rb") as exported:
                payload = BytesIO(exported.read())
            payload.seek(0)
            return send_file(payload, mimetype="video/mp4", as_attachment=True, download_name="flowclean_repaired.mp4")
    except subprocess.TimeoutExpired:
        return "Video processing timed out. Try a shorter or smaller video.", 504
    except Exception as exc:
        app.logger.exception("Video repair failed")
        return f"Video repair failed: {exc}", 500


# Background video jobs keep the mobile page responsive and expose real progress.
import threading
import uuid
import time

VIDEO_JOBS = {}
VIDEO_JOBS_LOCK = threading.Lock()

def _run_video_job(job_id, src_path, work_dir):
    from auto_video_cleaner import clean_video_auto
    output_path = os.path.join(work_dir, "flowclean_auto_repaired.mp4")
    def update(progress, message):
        with VIDEO_JOBS_LOCK:
            if job_id in VIDEO_JOBS:
                VIDEO_JOBS[job_id].update(progress=int(progress), message=message)
    try:
        update(3, "Reading video metadata and sampling reference frames…")
        clean_video_auto(src_path, output_path, progress_callback=update)
        with VIDEO_JOBS_LOCK:
            VIDEO_JOBS[job_id].update(status="complete", progress=100, message="Export ready", output_path=output_path)
    except Exception as exc:
        app.logger.exception("Video job failed")
        with VIDEO_JOBS_LOCK:
            VIDEO_JOBS[job_id].update(status="failed", progress=0, message="Processing stopped", error=str(exc)[:900])

@app.post("/auto-clean-video")
def auto_clean_video():
    video_file = request.files.get("video")
    if not video_file or not video_file.filename:
        return "Choose a video file.", 400
    work_dir = tempfile.mkdtemp(prefix="flowclean-")
    src_path = os.path.join(work_dir, "source.mp4")
    video_file.save(src_path)
    if os.path.getsize(src_path) > 120 * 1024 * 1024:
        import shutil; shutil.rmtree(work_dir, ignore_errors=True)
        return "Video exceeds the 120 MB upload limit.", 413
    job_id = uuid.uuid4().hex
    with VIDEO_JOBS_LOCK:
        VIDEO_JOBS[job_id] = {"status":"processing","progress":1,"message":"Upload complete. Starting frame analysis…","created":time.time(),"work_dir":work_dir}
    threading.Thread(target=_run_video_job,args=(job_id,src_path,work_dir),daemon=True).start()
    return {"job_id":job_id,"status":"processing"},202

@app.get("/video-job/<job_id>")
def video_job_status(job_id):
    with VIDEO_JOBS_LOCK:
        job = VIDEO_JOBS.get(job_id)
        if not job: return {"error":"Job not found or server restarted."},404
        return {k:job.get(k) for k in ("status","progress","message","error")}

@app.get("/video-job/<job_id>/download")
def video_job_download(job_id):
    with VIDEO_JOBS_LOCK:
        job = VIDEO_JOBS.get(job_id)
        if not job or job.get("status") != "complete": return "Export is not ready.",404
        path = job.get("output_path")
    if not path or not os.path.exists(path): return "Export file is no longer available.",404
    return send_file(path,mimetype="video/mp4",as_attachment=True,download_name="flowclean_auto_repaired.mp4")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
