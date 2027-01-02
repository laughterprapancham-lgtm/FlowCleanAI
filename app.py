from io import BytesIO
import cv2, numpy as np
from flask import Flask, request, send_file, render_template_string
from PIL import Image, ImageOps
app=Flask(__name__); app.config["MAX_CONTENT_LENGTH"]=200*1024*1024
PAGE=r"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>FlowCleanAI Smart Inpainting</title><style>*{box-sizing:border-box}body{font-family:Arial;background:#10121c;color:white;padding:16px}.card{max-width:760px;margin:auto;background:#202438;padding:20px;border-radius:16px}button,select{background:#765cff;color:white;border:0;padding:12px;border-radius:9px;margin:4px}input{accent-color:#927dff}.stage{width:100%;margin:14px auto;touch-action:none}canvas{width:100%;height:auto;display:block;cursor:crosshair}.muted{color:#bbb}</style></head><body><div class="card"><h2>SMART INPAINTING</h2><p>Paint over an object or blemish. Only painted pixels are repaired.</p><input id="file" type="file" accept="image/*"><p>Brush size <output id="bv">24</output> px <input id="brush" type="range" min="4" max="120" value="24"></p><p>Method <select id="method"><option value="telea">Telea</option><option value="ns">Navier–Stokes</option></select> Radius <input id="radius" type="range" min="1" max="15" value="5"><output id="rv">5</output></p><div class="stage"><canvas id="c"></canvas></div><button id="undo">UNDO</button><button id="clear">CLEAR MASK</button><button id="repair">SMART REPAIR</button><button id="save">DOWNLOAD PNG</button><p id="status" class="muted">Choose an image and paint the repair area.</p></div><script>
const c=document.getElementById('c'),x=c.getContext('2d'),m=document.createElement('canvas'),mc=m.getContext('2d');let src=null,result=null,strokes=[],stroke=[],down=false;const b=document.getElementById('brush'),r=document.getElementById('radius'),status=document.getElementById('status');b.oninput=()=>bv.value=b.value;r.oninput=()=>rv.value=r.value;
function draw(){if(!src)return;x.clearRect(0,0,c.width,c.height);x.drawImage(result||src,0,0);x.save();x.globalAlpha=.42;x.drawImage(m,0,0);x.restore()}
function pt(e){let z=c.getBoundingClientRect();return [(e.clientX-z.left)*c.width/z.width,(e.clientY-z.top)*c.height/z.height]}
function dab(p,q){mc.strokeStyle='white';mc.fillStyle='white';mc.lineWidth=b.value;mc.lineCap='round';mc.beginPath();mc.moveTo(...p);mc.lineTo(...q);mc.stroke();mc.beginPath();mc.arc(...q,b.value/2,0,Math.PI*2);mc.fill()}
c.onpointerdown=e=>{if(!src)return;down=true;stroke=[pt(e)];c.setPointerCapture(e.pointerId);dab(stroke[0],stroke[0]);draw()};c.onpointermove=e=>{if(!down)return;let p=pt(e);dab(stroke[stroke.length-1],p);stroke.push(p);draw()};c.onpointerup=()=>{if(down){down=false;strokes.push({points:stroke,size:+b.value});stroke=[];result=null}};
file.onchange=()=>{let im=new Image();im.onload=()=>{src=im;result=null;c.width=m.width=im.naturalWidth;c.height=m.height=im.naturalHeight;mc.clearRect(0,0,m.width,m.height);strokes=[];draw();status.textContent='Paint the object or blemish to repair.'};im.src=URL.createObjectURL(file.files[0])};
function rebuild(){mc.clearRect(0,0,m.width,m.height);for(let s of strokes){mc.lineWidth=s.size;mc.lineCap='round';mc.strokeStyle='white';mc.fillStyle='white';mc.beginPath();s.points.forEach((p,i)=>i?mc.lineTo(...p):mc.moveTo(...p));mc.stroke();if(s.points.length){mc.beginPath();mc.arc(...s.points[0],s.size/2,0,7);mc.fill()}}result=null;draw()}
undo.onclick=()=>{strokes.pop();rebuild()};clear.onclick=()=>{strokes=[];rebuild()};
repair.onclick=async()=>{if(!src)return;status.textContent='Repairing…';let fd=new FormData();fd.append('image',await(await fetch(src.src)).blob(),'source.png');fd.append('mask',await(await fetch(m.toDataURL())).blob(),'mask.png');fd.append('method',method.value);fd.append('radius',r.value);let res=await fetch('/inpaint',{method:'POST',body:fd});if(!res.ok){status.textContent=await res.text();return}result=new Image();result.onload=()=>{draw();status.textContent='Repair preview ready. Download PNG to save.'};result.src=URL.createObjectURL(await res.blob())};
save.onclick=()=>{if(!result){status.textContent='Run Smart Repair first.';return}let a=document.createElement('a');a.href=result.src;a.download='flowclean_repaired.png';a.click()};
</script><hr><h2>GEMINI / FLOW VIDEO CLEANER</h2><p>Upload a video you own. Detection currently uses a fast lower-right persistent-mark heuristic.</p><form id="vf"><input id="video" type="file" accept="video/*" required><button type="submit">AUTO CLEAN VIDEO</button></form><p id="vstatus" class="muted">Ready.</p><script>
document.getElementById('vf').onsubmit=async e=>{e.preventDefault();const f=document.getElementById('video').files[0];if(!f)return;const st=document.getElementById('vstatus');st.textContent='Uploading and processing… keep this page open.';const fd=new FormData();fd.append('video',f);try{const res=await fetch('/auto-clean-video',{method:'POST',body:fd});if(!res.ok){st.textContent=await res.text();return;}const blob=await res.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='flowclean_cleaned.mp4';a.click();st.textContent='Finished. Download started.';}catch(err){st.textContent='Processing failed: '+err.message;}};</script></body></html>"""
@app.get("/")
def home(): return render_template_string(PAGE)
@app.post("/inpaint")
def inpaint():
 f=request.files.get("image"); mf=request.files.get("mask")
 if not f or not mf:return "Image and painted mask are required.",400
 try:
  im=ImageOps.exif_transpose(Image.open(f)).convert("RGB"); mi=Image.open(mf).convert("L")
  if mi.size!=im.size:mi=mi.resize(im.size,Image.Resampling.NEAREST)
  src=cv2.cvtColor(np.array(im),cv2.COLOR_RGB2BGR); mask=np.where(np.array(mi)>10,255,0).astype(np.uint8)
  if not np.any(mask):return "Paint an area before repairing.",400
  method=cv2.INPAINT_NS if request.form.get("method")=="ns" else cv2.INPAINT_TELEA
  radius=max(1,min(15,int(request.form.get("radius",5))))
  out=cv2.cvtColor(cv2.inpaint(src,mask,radius,method),cv2.COLOR_BGR2RGB)
  buf=BytesIO();Image.fromarray(out).save(buf,"PNG");buf.seek(0)
  return send_file(buf,mimetype="image/png")
 except Exception as e:return f"Could not repair image: {e}",400
@app.get("/health")
def health():return {"status":"ok"}
import tempfile
import os
from flask import request, send_file
from auto_video_cleaner import clean_video_auto

@app.route("/auto-clean-video", methods=["POST"])
def auto_clean_video_route():
    video_file = request.files.get("video")
    if not video_file or not video_file.filename:
        return "Choose a video file first.", 400
    suffix = os.path.splitext(video_file.filename)[1].lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".3gp"}:
        return "Unsupported video format.", 400
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = os.path.join(tmpdir, "input" + suffix)
        out_path = os.path.join(tmpdir, "output_clean.mp4")
        try:
            video_file.save(in_path)
            if os.path.getsize(in_path) <= 0:
                return "Uploaded video is empty.", 400
            clean_video_auto(in_path, out_path)
            if not os.path.isfile(out_path) or os.path.getsize(out_path) <= 0:
                return "Cleaner did not produce a valid output video.", 500
            with open(out_path, "rb") as output:
                payload = output.read()
            return send_file(BytesIO(payload), mimetype="video/mp4",
                             as_attachment=True, download_name="flowclean_cleaned.mp4")
        except Exception as exc:
            app.logger.exception("Video cleaning failed")
            return "Video processing failed: " + str(exc), 500
