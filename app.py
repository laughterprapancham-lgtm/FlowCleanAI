from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pathlib import Path
import subprocess, uuid, json, html

app = FastAPI(title="FlowClean AI")
BASE = Path(__file__).parent
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True)
OUTPUTS.mkdir(exist_ok=True)

MAX_UPLOAD_BYTES = 300 * 1024 * 1024

async def save_upload(upload: UploadFile, destination: Path):
    # Stream in 1 MB chunks to avoid loading a large video into RAM.
    total = 0
    with destination.open("wb") as target:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                destination.unlink(missing_ok=True)
                raise ValueError("File too large (max 300 MB)")
            target.write(chunk)
    return total

@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!DOCTYPE html><html><head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>FlowClean AI</title><link rel="manifest" href="/manifest.json"><meta name="theme-color" content="#10121c"><link rel="icon" href="/icon.svg">
    <style>
    body{background:#10121c;color:white;font-family:Arial;padding:20px}
    .card{background:#202438;padding:20px;border-radius:16px;margin-top:20px}
    button{background:#765cff;color:white;border:0;padding:15px;border-radius:10px;font-size:16px}
    input{margin:15px 0;max-width:100%}
    img,video{width:100%;border-radius:12px;margin-top:12px}
    a{color:#a99aff}
    </style></head><body><h1 style="color:#9b83ff">
<img src="/static/launchericon-192x192.png" width="65" style="vertical-align:middle">
FLOWCLEAN AI
</h1>
    <div class="card">
    <h2>Image & Video Inspector</h2>
    <form id="inspectForm" action="/inspect" method="post" enctype="multipart/form-data">
    <input id="mediaInput" type="file" name="media" accept="image/*,video/*" required>
    <br><button id="inspectBtn" type="submit">UPLOAD & INSPECT</button>
    </form>
    <div id="uploadStatus" role="status" aria-live="polite" style="margin-top:12px;display:none">
      <p id="statusText">Preparing upload…</p>
      <progress id="uploadProgress" value="0" max="100" style="width:100%;height:18px"></progress>
    </div>
    <p>Fast technical inspection for your own media. Upload progress appears immediately; analysis starts after upload completes.</p>
    <hr><h3>Video Frame Inspector</h3>
    <form action="/frames" method="post" enctype="multipart/form-data">
    <input type="file" name="media" accept="video/*" required><br>
    <label>Frames to extract (2–12):</label><br>
    <input type="number" name="count" value="6" min="2" max="12"><br>
    <button type="submit">EXTRACT VIDEO FRAMES</button></form>
    </div><script>
    const form=document.getElementById("inspectForm");
    form.addEventListener("submit",function(e){
      e.preventDefault();
      const input=document.getElementById("mediaInput");
      if(!input.files.length)return;
      const file=input.files[0],data=new FormData(form),xhr=new XMLHttpRequest();
      const panel=document.getElementById("uploadStatus"),bar=document.getElementById("uploadProgress"),label=document.getElementById("statusText"),btn=document.getElementById("inspectBtn");
      panel.style.display="block";bar.value=0;label.textContent="Uploading "+file.name+"…";btn.disabled=true;btn.textContent="UPLOADING…";
      xhr.open("POST","/inspect",true);
      xhr.upload.onprogress=function(ev){if(ev.lengthComputable){const p=Math.round(ev.loaded/ev.total*100);bar.value=p;label.textContent="Uploading: "+p+"% ("+(ev.loaded/1048576).toFixed(1)+" / "+(ev.total/1048576).toFixed(1)+" MB)";}};
      xhr.upload.onload=function(){label.textContent="Upload complete. Inspecting media…";};
      xhr.onload=function(){if(xhr.status>=200&&xhr.status<300){document.open();document.write(xhr.responseText);document.close();}else{label.textContent="Upload/inspection failed ("+xhr.status+"). Please retry.";btn.disabled=false;btn.textContent="UPLOAD & INSPECT";}};
      xhr.onerror=function(){label.textContent="Network error. Check connection and retry.";btn.disabled=false;btn.textContent="UPLOAD & INSPECT";};
      xhr.send(data);
    });
    if("serviceWorker" in navigator){window.addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(console.error));}
    </script></body></html>
    """

@app.post("/inspect", response_class=HTMLResponse)
async def inspect(media: UploadFile = File(...)):
    name = Path(media.filename or "upload").name
    ext = Path(name).suffix.lower()
    allowed = {".jpg",".jpeg",".png",".webp",".mp4",".mov",".m4v",".webm"}
    if ext not in allowed:
        return HTMLResponse("<h2>Unsupported file type</h2><a href='/'>Go back</a>",400)

    uid = uuid.uuid4().hex[:12]
    dest = UPLOADS / f"{uid}{ext}"
    try:
        file_size = await save_upload(media, dest)
    except ValueError as e:
        return HTMLResponse(f"<h2>{html.escape(str(e))}</h2><a href='/'>Go back</a>",413)

    details = []
    preview = ""
    if ext in {".jpg",".jpeg",".png",".webp"}:
        try:
            from PIL import Image
            im = Image.open(dest)
            details = [f"Type: Image ({im.format})",
                       f"Resolution: {im.width} × {im.height}",
                       f"Mode: {im.mode}",
                       f"File size: {file_size/1024/1024:.2f} MB"]
            preview = f'<img src="/media/{uid}{ext}">'
        except Exception as e:
            details = [f"Image inspection error: {e}"]
    else:
        try:
            result = subprocess.run(
                ["ffprobe","-v","error","-show_entries",
                 "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
                 "-of","json",str(dest)],
                capture_output=True,text=True,timeout=30
            )
            info = json.loads(result.stdout)
            fmt = info.get("format",{})
            details = [f"Duration: {float(fmt.get('duration',0)):.2f} seconds",
                       f"File size: {file_size/1024/1024:.2f} MB"]
            for s in info.get("streams",[]):
                if s.get("codec_type") == "video":
                    details += [f"Video codec: {s.get('codec_name','unknown')}",
                                f"Resolution: {s.get('width')} × {s.get('height')}",
                                f"Frame rate: {s.get('r_frame_rate')}"]
                elif s.get("codec_type") == "audio":
                    details += [f"Audio codec: {s.get('codec_name','unknown')}"]
            preview = f'<video controls playsinline preload="metadata" src="/media/{uid}{ext}"></video>'
        except Exception as e:
            details = [f"Video inspection error: {e}"]

    rows = "".join(f"<li>{html.escape(str(x))}</li>" for x in details)
    return f"""<!DOCTYPE html><html><head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>body{{background:#10121c;color:white;font-family:Arial;padding:18px}}
    .card{{background:#202438;padding:16px;border-radius:14px}}
    img,video{{width:100%;border-radius:12px;margin-top:15px}}
    a{{color:#ad9aff}}</style></head><body>
    <h1 style="color:#9b83ff">INSPECTION RESULT</h1>
    <div class="card"><h3>{html.escape(name)}</h3>
    <ul>{rows}</ul>{preview}
    <p><a href="/">← Inspect another file</a></p></div></body></html>"""

@app.get("/media/{filename}")
def get_media(filename: str):
    path = UPLOADS / Path(filename).name
    if not path.is_file():
        return HTMLResponse("File not found",404)
    return FileResponse(
        path,
        headers={"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=3600"},
    )


@app.post("/frames", response_class=HTMLResponse)
async def frames(media: UploadFile = File(...), count: int = Form(6)):
    name = Path(media.filename or "video.mp4").name
    ext = Path(name).suffix.lower()
    if ext not in {".mp4",".mov",".m4v",".webm"}:
        return HTMLResponse("Please upload a video file. <a href='/'>Go back</a>",400)
    count = max(2, min(12, count))
    uid = uuid.uuid4().hex[:10]
    video = UPLOADS / f"{uid}{ext}"
    try:
        await save_upload(media, video)
    except ValueError as e:
        return HTMLResponse(f"{html.escape(str(e))}<br><a href='/'>Go back</a>",413)
    folder = OUTPUTS / uid
    folder.mkdir(exist_ok=True)
    try:
        probe = subprocess.run(
            ["ffprobe","-v","error","-show_entries","format=duration",
             "-of","default=noprint_wrappers=1:nokey=1",str(video)],
            capture_output=True,text=True,timeout=30,check=True)
        duration = float(probe.stdout.strip())
        if duration <= 0:
            raise ValueError("Invalid video duration")
        images=[]
        for i in range(count):
            sec = min(duration-0.05, duration*(i+0.5)/count)
            frame = folder / f"frame_{i+1:02d}.jpg"
            subprocess.run(["ffmpeg","-y","-ss",str(max(0,sec)),"-i",str(video),
                            "-frames:v","1","-q:v","3",str(frame)],
                           capture_output=True,timeout=45,check=True)
            images.append(f'<div><p>Frame {i+1} — {sec:.2f}s</p><img src="/frames-file/{uid}/frame_{i+1:02d}.jpg"></div>')
        return HTMLResponse(f"""<html><head><meta name="viewport" content="width=device-width,initial-scale=1">
        <style>body{{background:#10121c;color:white;font-family:Arial;padding:16px}}img{{width:100%;border-radius:12px}}div{{background:#202438;padding:12px;border-radius:12px;margin:14px 0}}a{{color:#ad9aff}}</style></head>
        <body><h2>VIDEO FRAME INSPECTOR</h2><p>Duration: {duration:.2f} seconds · Frames: {count}</p>
        {''.join(images)}
        <p><a href="/report/{uid}" download>⬇ DOWNLOAD FRAME ANALYSIS ZIP</a></p>
        <a href="/">← Back</a></body></html>""")
    except Exception as e:
        return HTMLResponse(f"Frame extraction failed: {html.escape(str(e))}<br><a href='/'>Back</a>",500)

@app.get("/frames-file/{uid}/{filename}")
def frame_file(uid: str, filename: str):
    if not uid.isalnum() or not filename.startswith("frame_") or not filename.endswith(".jpg"):
        return HTMLResponse("Invalid path",400)
    path = OUTPUTS / uid / filename
    if not path.is_file():
        return HTMLResponse("Not found",404)
    return FileResponse(path,media_type="image/jpeg")

from zipfile import ZipFile, ZIP_DEFLATED

@app.get("/report/{uid}")
def download_report(uid: str):
    folder = OUTPUTS / uid
    if not folder.is_dir():
        return HTMLResponse("Report not found",404)
    files = sorted(folder.glob("frame_*.jpg"))
    if not files:
        return HTMLResponse("No frames found",404)
    report = folder / "frame_report.txt"
    lines = ["FLOWCLEAN AI - FRAME ANALYSIS REPORT",""]
    for f in files:
        try:
            from PIL import Image
            im = Image.open(f)
            lines.append(f"{f.name}: {im.width}x{im.height}, {f.stat().st_size/1024:.1f} KB")
        except Exception:
            lines.append(f"{f.name}: {f.stat().st_size} bytes")
    report.write_text("\n".join(lines))
    archive = folder / "frame_analysis.zip"
    with ZipFile(archive,"w",ZIP_DEFLATED) as z:
        for f in files:
            z.write(f,f.name)
        z.write(report,report.name)
    return FileResponse(archive,filename="FlowClean_Frame_Analysis.zip")



@app.get("/manifest.json")
def pwa_manifest():
    return FileResponse(BASE / "static" / "manifest.json", media_type="application/manifest+json")

@app.get("/sw.js")
def pwa_worker():
    return FileResponse(BASE / "static" / "sw.js", media_type="application/javascript", headers={"Service-Worker-Allowed": "/"})

@app.get("/icon.svg")
def pwa_icon():
    return FileResponse(BASE / "static" / "icon.svg", media_type="image/svg+xml")
