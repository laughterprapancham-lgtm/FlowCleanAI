from io import BytesIO
from flask import Flask, request, send_file, render_template_string
from PIL import Image, ImageOps
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024
PAGE = """<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>Image Cropper</title>
<style>body{font-family:Arial;background:#10121c;color:#fff;margin:0;padding:22px}.card{max-width:560px;margin:auto;background:#202438;padding:22px;border-radius:18px}button{background:#765cff;color:white;border:0;padding:14px 18px;border-radius:10px;font-weight:bold}input{width:100%;margin:14px 0}label{display:block;margin-top:12px;color:#ddd}</style></head><body><div class='card'><h1>IMAGE CROPPER</h1><p>Upload an image, adjust the centered crop, and download a new copy.</p><form action='/crop' method='post' enctype='multipart/form-data'><input type='file' name='image' accept='image/*' required>
<label>Crop width: <output id='wv'>90</output>%</label><input type='range' name='width' min='10' max='100' value='90' oninput="wv.value=this.value">
<label>Crop height: <output id='hv'>90</output>%</label><input type='range' name='height' min='10' max='100' value='90' oninput="hv.value=this.value">
<button type='submit'>CROP & DOWNLOAD</button></form><p>Centered crop • Original file is not changed</p></div></body></html>"""
@app.get("/")
def home(): return render_template_string(PAGE)
@app.post("/crop")
def crop():
    f=request.files.get("image")
    if not f or not f.filename: return "Choose an image",400
    try:
        im=ImageOps.exif_transpose(Image.open(f)).convert("RGBA")
        w,h=im.size
        cw=max(1,int(w*max(10,min(100,int(request.form.get("width",90))))/100))
        ch=max(1,int(h*max(10,min(100,int(request.form.get("height",90))))/100))
        x=(w-cw)//2; y=(h-ch)//2
        out=im.crop((x,y,x+cw,y+ch))
        buf=BytesIO(); out.save(buf,"PNG"); buf.seek(0)
        return send_file(buf,mimetype="image/png",as_attachment=True,download_name="image_cropped.png")
    except Exception as e: return f"Could not crop image: {e}",400
