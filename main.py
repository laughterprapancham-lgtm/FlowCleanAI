from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageOps
from kivy.app import App
from kivy.lang import Builder
from kivy.properties import StringProperty, NumericProperty, ObjectProperty
from kivy.uix.widget import Widget
from kivy.graphics import Color, Line, Ellipse
from kivy.utils import platform
from plyer import filechooser
KV=r"""
BoxLayout:
 orientation:"vertical"
 padding:"8dp"
 spacing:"5dp"
 canvas.before:
  Color:
   rgba:(.05,.06,.1,1)
  Rectangle:
   pos:self.pos
   size:self.size
 Label:
  text:"SMART INPAINTING"
  size_hint_y:None
  height:"36dp"
  color:(.7,.6,1,1)
  bold:True
 Button:
  text:"CHOOSE IMAGE"
  size_hint_y:None
  height:"44dp"
  on_release:app.pick()
 PaintArea:
  id:paint
  size_hint_y:1
 Label:
  text:"Brush: "+str(int(app.brush))+" px"
  size_hint_y:None
  height:"22dp"
  color:"white"
 Slider:
  min:4
  max:100
  value:24
  size_hint_y:None
  height:"28dp"
  on_value:app.brush=self.value
 BoxLayout:
  size_hint_y:None
  height:"42dp"
  Button:
   text:"TELEA"
   on_release:app.method="telea"
  Button:
   text:"NS"
   on_release:app.method="ns"
  Button:
   text:"UNDO"
   on_release:app.undo()
  Button:
   text:"CLEAR"
   on_release:app.clear()
 Button:
  text:"SMART REPAIR"
  size_hint_y:None
  height:"46dp"
  on_release:app.repair()
 Button:
  text:"SAVE REPAIRED PNG"
  size_hint_y:None
  height:"44dp"
  on_release:app.save()
 Label:
  text:app.status
  size_hint_y:None
  height:"38dp"
  color:(.7,.95,.75,1)
  text_size:self.width,None
"""
class PaintArea(Widget):
 def on_touch_down(self,t):
  if self.collide_point(*t.pos) and self.app and self.app.image is not None:
   t.grab(self);self.app.start(self.map(t.pos));return True
  return super().on_touch_down(t)
 def on_touch_move(self,t):
  if t.grab_current is self:self.app.move(self.map(t.pos));return True
  return super().on_touch_move(t)
 def on_touch_up(self,t):
  if t.grab_current is self:t.ungrab(self);self.app.finish();return True
  return super().on_touch_up(t)
 def map(self,pos):
  w,h=self.app.image.size;scale=min(self.width/w,self.height/h);dw,dh=w*scale,h*scale
  left=self.x+(self.width-dw)/2;bottom=self.y+(self.height-dh)/2
  return (max(0,min(w-1,int((pos[0]-left)/scale))),max(0,min(h-1,int((self.height-(pos[1]-bottom))/scale))))
 def mark(self,pts,size):
  if not pts:return
  with self.canvas:
   Color(1,.2,.2,.7)
   if len(pts)==1:
    x,y=pts[0];Ellipse(pos=(x-size/2,y-size/2),size=(size,size))
   else:Line(points=[v for p in pts for v in p],width=max(1,size/2),cap="round",joint="round")
class SmartInpainting(App):
 status=StringProperty("Choose an image and paint an area.")
 brush=NumericProperty(24);method=StringProperty("telea")
 image=None;fixed=None;mask=None;strokes=[];current=[]
 def build(self):
  self.root=Builder.load_string(KV);self.root.ids.paint.app=self;return self.root
 def pick(self):
  filechooser.open_file(on_selection=self.selected,filters=[("Images","*.png","*.jpg","*.jpeg","*.webp")])
 def selected(self,files):
  if not files:return
  try:
   self.path=files[0];self.image=ImageOps.exif_transpose(Image.open(self.path)).convert("RGB")
   self.mask=np.zeros((self.image.height,self.image.width),np.uint8);self.fixed=None;self.strokes=[]
   self.status=f"Loaded {self.image.width}×{self.image.height}. Paint over area."
   self.show(self.image)
  except Exception as e:self.status=f"Open failed: {e}"
 def start(self,p):self.current=[p];self.paint(p,p)
 def move(self,p):
  if self.current:self.paint(self.current[-1],p);self.current.append(p)
 def paint(self,a,b):
  size=int(self.brush);cv2.line(self.mask,a,b,255,size,cv2.LINE_AA);self.root.ids.paint.mark([a,b],size);self.fixed=None
 def finish(self):
  if self.current:self.strokes.append((self.current[:],int(self.brush)))
  self.current=[]
 def redraw_mask(self):
  self.mask[:]=0;self.root.ids.paint.canvas.clear()
  for pts,size in self.strokes:
   if len(pts)==1:cv2.circle(self.mask,pts[0],max(1,size//2),255,-1)
   else:
    for a,b in zip(pts,pts[1:]):cv2.line(self.mask,a,b,255,size,cv2.LINE_AA)
   self.root.ids.paint.mark(pts,size)
  self.fixed=None
 def undo(self):
  if self.strokes:self.strokes.pop();self.redraw_mask()
 def clear(self):
  if self.mask is not None:self.strokes=[];self.redraw_mask();self.show(self.image);self.status="Mask cleared."
 def show(self,im):
  from kivy.core.image import Image as CoreImage
  from io import BytesIO
  buf=BytesIO();im.save(buf,format="PNG");buf.seek(0)
  self.root.ids.paint.canvas.before.clear()
  with self.root.ids.paint.canvas.before:
   Color(1,1,1,1)
   from kivy.graphics import Rectangle
   tex=CoreImage(buf,ext="png").texture
   Rectangle(texture=tex,pos=self.root.ids.paint.pos,size=self.root.ids.paint.size)
 def repair(self):
  if self.image is None:self.status="Choose an image first.";return
  if not np.any(self.mask):self.status="Paint an area first.";return
  try:
   src=cv2.cvtColor(np.array(self.image),cv2.COLOR_RGB2BGR)
   flag=cv2.INPAINT_NS if self.method=="ns" else cv2.INPAINT_TELEA
   out=cv2.inpaint(src,self.mask,5,flag)
   self.fixed=Image.fromarray(cv2.cvtColor(out,cv2.COLOR_BGR2RGB));self.show(self.fixed)
   self.status="Repair preview ready. Save PNG when satisfied."
  except Exception as e:self.status=f"Repair failed: {e}"
 def save(self):
  if self.fixed is None:self.status="Run Smart Repair first.";return
  try:
   folder=Path("/storage/emulated/0/Pictures/FlowCleanAI") if platform=="android" else Path(self.user_data_dir)/"exports"
   folder.mkdir(parents=True,exist_ok=True);dest=folder/(Path(self.path).stem+"_repaired.png");self.fixed.save(dest,"PNG")
   self.status=f"Saved: {dest}"
  except Exception as e:self.status=f"Save failed: {e}"
if __name__=="__main__":SmartInpainting().run()
