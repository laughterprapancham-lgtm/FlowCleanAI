from pathlib import Path
from io import BytesIO
import os
import threading
import numpy as np
import cv2
from PIL import Image, ImageOps
from kivy.app import App
from kivy.lang import Builder
from kivy.clock import Clock
from kivy.properties import StringProperty, NumericProperty
from kivy.uix.widget import Widget
from kivy.graphics import Color, Line, Ellipse, Rectangle
from kivy.core.image import Image as CoreImage
from kivy.utils import platform
from plyer import filechooser

KV = r"""
#:import dp kivy.metrics.dp
BoxLayout:
    orientation: "vertical"
    padding: dp(16)
    spacing: dp(12)
    canvas.before:
        Color:
            rgba: (0.035, 0.045, 0.065, 1)
        Rectangle:
            pos: self.pos
            size: self.size

    BoxLayout:
        size_hint_y: None
        height: dp(58)
        spacing: dp(10)
        BoxLayout:
            orientation: "vertical"
            spacing: dp(1)
            Label:
                text: "FLOWCLEAN FLOW"
                color: (0.36, 0.78, 1, 1)
                bold: True
                font_size: "22sp"
                halign: "left"
                valign: "middle"
                text_size: self.size
            Label:
                text: "GEMINI / FLOW VIDEO CLEANER"
                color: (.57, .63, .72, 1)
                font_size: "10sp"
                halign: "left"
                valign: "top"
                text_size: self.size
        Label:
            text: "AI"
            size_hint_x: None
            width: dp(42)
            color: (0.55, .88, .74, 1)
            bold: True
            font_size: "17sp"

    Label:
        text: "Remove unwanted marks from your media"
        size_hint_y: None
        height: dp(28)
        color: (.88, .91, .96, 1)
        font_size: "17sp"
        bold: True
        halign: "left"
        text_size: self.size

    BoxLayout:
        size_hint_y: None
        height: dp(52)
        spacing: dp(10)
        Button:
            text: "＋  IMAGE"
            on_release: app.pick()
            background_normal: ""
            background_color: (.12, .27, .39, 1)
            color: (.82, .92, 1, 1)
            bold: True
        Button:
            text: "▶  VIDEO"
            on_release: app.pick_video()
            background_normal: ""
            background_color: (.12, .27, .39, 1)
            color: (.82, .92, 1, 1)
            bold: True

    BoxLayout:
        orientation: "vertical"
        padding: dp(8)
        spacing: dp(5)
        canvas.before:
            Color:
                rgba: (.075, .09, .12, 1)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(18)]
        PaintArea:
            id: paint
            size_hint_y: 1
        Label:
            text: "IMAGE PREVIEW"
            size_hint_y: None
            height: dp(20)
            color: (.54, .63, .72, 1)
            font_size: "10sp"
            bold: True

    BoxLayout:
        orientation: "vertical"
        size_hint_y: None
        height: dp(94)
        padding: dp(10)
        spacing: dp(4)
        canvas.before:
            Color:
                rgba: (.075, .09, .12, 1)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(14)]
        Label:
            text: "VIDEO DETECTION PREVIEW"
            size_hint_y: None
            height: dp(17)
            color: (.54, .63, .72, 1)
            font_size: "10sp"
            bold: True
        VideoPreview:
            id: video_preview

    GridLayout:
        cols: 2
        size_hint_y: None
        height: dp(156)
        spacing: dp(10)
        Button:
            text: "AUTO DETECT IMAGE"
            on_release: app.scan_image()
            background_normal: ""
            background_color: (.12, .40, .65, 1)
            color: (1, 1, 1, 1)
            bold: True
        Button:
            text: "CLEAN FLOW VIDEO"
            on_release: app.start_auto_video()
            background_normal: ""
            background_color: (.12, .58, .40, 1)
            color: (1, 1, 1, 1)
            bold: True
        Button:
            text: "REPAIR IMAGE"
            on_release: app.repair()
            background_normal: ""
            background_color: (.12, .53, .78, 1)
            color: (1, 1, 1, 1)
            bold: True
        Button:
            text: "UNDO BRUSH"
            on_release: app.undo()
            background_normal: ""
            background_color: (.13, .16, .21, 1)
            color: (.83, .88, .94, 1)
        Button:
            text: "CLEAR MASK"
            on_release: app.clear()
            background_normal: ""
            background_color: (.13, .16, .21, 1)
            color: (.83, .88, .94, 1)
        Button:
            text: "VOICE COMMAND"
            on_release: app.listen_remove_command()
            background_normal: ""
            background_color: (.13, .16, .21, 1)
            color: (.83, .88, .94, 1)
        Button:
            text: "SAVE CLEAN IMAGE"
            on_release: app.save()
            background_normal: ""
            background_color: (.13, .16, .21, 1)
            color: (.83, .88, .94, 1)

    BoxLayout:
        orientation: "vertical"
        size_hint_y: None
        height: dp(72)
        padding: dp(12)
        spacing: dp(4)
        canvas.before:
            Color:
                rgba: (.075, .09, .12, 1)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(12)]
        Label:
            text: "STATUS"
            size_hint_y: None
            height: dp(16)
            color: (.47, .72, .91, 1)
            font_size: "10sp"
            bold: True
            halign: "left"
            text_size: self.size
        Label:
            text: app.status
            color: (.88, .91, .95, 1)
            font_size: "12sp"
            text_size: self.width, None
            halign: "left"
            valign: "middle"

    Label:
        text: "Tip: use media you own or have permission to edit."
        size_hint_y: None
        height: dp(18)
        color: (.42, .48, .56, 1)
        font_size: "9sp"
"""



class PaintArea(Widget):
    """Image canvas with touch-to-mask painting in source-image coordinates."""
    def _image_point(self, touch):
        app = self.app
        if app is None or app.image is None or self.width <= 0 or self.height <= 0:
            return None
        iw, ih = app.image.size
        scale = min(self.width / float(iw), self.height / float(ih))
        dw, dh = iw * scale, ih * scale
        left = self.x + (self.width - dw) / 2.0
        bottom = self.y + (self.height - dh) / 2.0
        if not (left <= touch.x <= left + dw and bottom <= touch.y <= bottom + dh):
            return None
        x = int((touch.x - left) / scale)
        y = int(ih - (touch.y - bottom) / scale)
        return (max(0, min(iw - 1, x)), max(0, min(ih - 1, y)))

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        point = self._image_point(touch)
        if point is not None and self.app is not None:
            self.app.start(point)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.app is not None and self.app.current:
            point = self._image_point(touch)
            if point is not None:
                self.app.move(point)
                return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self.app is not None and self.app.current:
            self.app.finish()
            return True
        return super().on_touch_up(touch)

    def mark(self, pts, size):
        if not pts or self.app is None or self.app.image is None:
            return
        iw, ih = self.app.image.size
        scale = min(self.width / float(iw), self.height / float(ih))
        dw, dh = iw * scale, ih * scale
        left = self.x + (self.width - dw) / 2.0
        bottom = self.y + (self.height - dh) / 2.0
        display = [(left + x * scale, bottom + (ih - y) * scale) for x, y in pts]
        brush_size = max(2, size * scale)
        with self.canvas.after:
            Color(1.0, 0.18, 0.12, 0.72)
            if len(display) == 1:
                Ellipse(pos=(display[0][0] - brush_size / 2,
                             display[0][1] - brush_size / 2),
                        size=(brush_size, brush_size))
            else:
                Line(points=[v for point in display for v in point],
                     width=brush_size, cap="round", joint="round")



class VideoPreview(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = None
        self.bind(pos=self.redraw, size=self.redraw)
        self._image = None
        self._boxes = []

    def set_preview(self, image, boxes):
        self._image = image
        self._boxes = boxes
        self.redraw()

    def redraw(self, *args):
        self.canvas.clear()
        with self.canvas:
            Color(.10, .12, .17, 1)
            Rectangle(pos=self.pos, size=self.size)
            if self._image is None:
                return
            buf = BytesIO()
            self._image.save(buf, format="PNG")
            buf.seek(0)
            texture = CoreImage(buf, ext="png").texture
            iw, ih = self._image.size
            scale = min(self.width / max(1, iw), self.height / max(1, ih))
            dw, dh = iw * scale, ih * scale
            left = self.x + (self.width - dw) / 2
            bottom = self.y + (self.height - dh) / 2
            Rectangle(texture=texture, pos=(left, bottom), size=(dw, dh))
            for x, y, w, h in self._boxes:
                Color(1, .12, .08, .95)
                Line(rectangle=(left + x * scale,
                                bottom + (ih - y - h) * scale,
                                max(2, w * scale), max(2, h * scale)),
                     width=2.2)


class SmartInpainting(App):
    status = StringProperty("Choose an image to paint or a video to auto-clean.")
    brush = NumericProperty(24)
    method = StringProperty("telea")
    image = None
    fixed = None
    mask = None
    path = None
    video_path = None
    video_name = None
    video_importing = False
    video_request_code = 49281
    voice_request_code = 49282
    processing = False
    picker_bound = False
    image_request_code = 49280
    strokes = []
    current = []
    video_mask = None
    video_preview_frame = None
    video_boxes = []
    video_detecting = False
    image_boxes = []
    image_scanned = False

    def build(self):
        self.root = Builder.load_string(KV)
        self.root.ids.paint.app = self
        self.root.ids.video_preview.app = self
        self.strokes = []
        self.current = []
        if platform == "android":
            try:
                from android import activity
                activity.bind(on_activity_result=self._on_picker_result)
                self.picker_bound = True
            except Exception as e:
                self.status = f"Android picker setup error: {e}"
        return self.root

    def set_status(self, text):
        Clock.schedule_once(lambda dt: setattr(self, "status", text))

    # --- IMAGE SELECTION & INPAINTING ---
    def pick(self):
        if platform == "android":
            self._launch_document_picker("image/*", self.image_request_code)
        else:
            filechooser.open_file(
                on_selection=self.selected,
                filters=["image"],
            )

    def selected(self, files):
        # SAF callbacks are not guaranteed to arrive on Kivy's UI thread.
        # All image decoding that updates widgets/canvas is dispatched to the UI thread.
        Clock.schedule_once(lambda dt: self._selected_on_ui(files), 0)

    def _selected_on_ui(self, files):
        if not files:
            self.status = "No image selected."
            return
        source = files[0] if isinstance(files, (list, tuple)) else files
        try:
            source = str(source)
            if source.startswith("content://"):
                source, display_name, copied_bytes = self._copy_uri_to_file(
                    source, "selected_image"
                )
            if not os.path.isfile(source):
                raise FileNotFoundError(source)
            self.path = source
            file_size = os.path.getsize(self.path)
            if file_size <= 0:
                raise RuntimeError("Selected image is empty (0 bytes). Please choose it again.")
            with Image.open(self.path) as opened:
                opened.verify()
            with Image.open(self.path) as opened:
                self.image = ImageOps.exif_transpose(opened).convert("RGB")
            self.mask = np.zeros((self.image.height, self.image.width), np.uint8)
            self.fixed = None
            self.strokes = []
            size_kb = file_size / 1024.0
            self.status = (
                f"Loaded image ({size_kb:.0f} KB) "
                f"{self.image.width}x{self.image.height}. Paint over area."
            )
            self.show(self.image)
        except Exception as e:
            self.status = f"Open failed: {e}"

    def start(self, p):
        self.current = [p]
        self.paint(p, p)

    def move(self, p):
        if self.current:
            self.paint(self.current[-1], p)
            self.current.append(p)

    def paint(self, a, b):
        size = int(self.brush)
        cv2.line(self.mask, a, b, 255, size, cv2.LINE_AA)
        self.root.ids.paint.mark([a, b], size)
        self.fixed = None
        self.image_scanned = True

    def finish(self):
        if self.current:
            self.strokes.append((self.current[:], int(self.brush)))
        self.current = []

    def redraw_mask(self):
        self.mask[:] = 0
        self.root.ids.paint.canvas.after.clear()
        for pts, size in self.strokes:
            if len(pts) == 1:
                cv2.circle(self.mask, pts[0], max(1, size // 2), 255, -1)
            else:
                for a, b in zip(pts, pts[1:]):
                    cv2.line(self.mask, a, b, 255, size, cv2.LINE_AA)
            self.root.ids.paint.mark(pts, size)
        self.fixed = None

    def undo(self):
        if self.strokes:
            self.strokes.pop()
            self.redraw_mask()

    def clear(self):
        if self.mask is not None:
            self.strokes = []
            self.redraw_mask()
            self.show(self.image)
            self.image_scanned = False
            self.status = "Mask cleared."

    def show(self, im):
        buf = BytesIO()
        im.save(buf, format="PNG")
        buf.seek(0)
        self.root.ids.paint.canvas.after.clear()
        self.root.ids.paint.canvas.before.clear()
        area = self.root.ids.paint
        image_w, image_h = im.size
        scale = min(area.width / image_w, area.height / image_h)
        draw_w, draw_h = image_w * scale, image_h * scale
        draw_pos = (area.x + (area.width - draw_w) / 2,
                    area.y + (area.height - draw_h) / 2)
        with area.canvas.before:
            Color(1, 1, 1, 1)
            tex = CoreImage(buf, ext="png").texture
            Rectangle(texture=tex, pos=draw_pos, size=(draw_w, draw_h))
            if im is self.image and self.image_scanned:
                for bx, by, bw, bh in self.image_boxes:
                    Color(1, .08, .06, .95)
                    Line(
                        rectangle=(draw_pos[0] + bx * scale,
                                   draw_pos[1] + (image_h - by - bh) * scale,
                                   max(2, bw * scale), max(2, bh * scale)),
                        width=2.0,
                    )

    @staticmethod
    def _candidate_regions(gray, color_bgr=None, corner_bias=True):
        """
        Conservative full-frame overlay candidate detector.
        This is a classical CV heuristic, not semantic AI: it favours compact,
        bright/contrasting, low-texture marks and can miss dark/transparent logos.
        """
        h, w = gray.shape[:2]
        scale = min(1.0, 1400.0 / max(h, w))
        if scale < 1.0:
            sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
            work = cv2.resize(gray, (sw, sh), interpolation=cv2.INTER_AREA)
            color_work = cv2.resize(color_bgr, (sw, sh), interpolation=cv2.INTER_AREA) if color_bgr is not None else None
        else:
            work = gray
            color_work = color_bgr

        blur = cv2.GaussianBlur(work, (0, 0), 2.0)
        local_detail = cv2.absdiff(work, blur)
        # Candidate families: bright glyphs, locally contrasted glyphs, and
        # bright/saturated coloured logo pixels.
        bright = cv2.inRange(work, 178, 255)
        contrast = cv2.inRange(local_detail, 10, 90)
        low_texture = cv2.inRange(local_detail, 0, 42)
        candidate = cv2.bitwise_and(bright, low_texture)
        candidate = cv2.bitwise_or(candidate, cv2.bitwise_and(bright, contrast))
        if color_work is not None:
            hsv = cv2.cvtColor(color_work, cv2.COLOR_BGR2HSV)
            coloured = cv2.inRange(hsv, np.array([0, 75, 150], np.uint8),
                                   np.array([179, 255, 255], np.uint8))
            candidate = cv2.bitwise_or(candidate, cv2.bitwise_and(coloured, low_texture))

        # Search the whole frame. Corners get a small sensitivity boost, not
        # an exclusive search region.
        if corner_bias:
            bias = np.zeros(candidate.shape, np.uint8)
            hh, ww = candidate.shape
            bh, bw = max(1, int(hh * .28)), max(1, int(ww * .28))
            bias[:bh, :bw] = 1
            bias[:bh, ww-bw:] = 1
            bias[hh-bh:, :bw] = 1
            bias[hh-bh:, ww-bw:] = 1
            boosted = cv2.bitwise_and(candidate, bias * 255)
            candidate = cv2.bitwise_or(candidate, boosted)

        close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 3))
        candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE, close_kernel, iterations=2)
        candidate = cv2.dilate(candidate, np.ones((3, 3), np.uint8), iterations=1)

        count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, 8)
        regions = []
        area_total = float(work.shape[0] * work.shape[1])
        min_area = max(10, int(area_total * 0.000015))
        max_area = int(area_total * 0.035)
        for idx in range(1, count):
            x, y, rw, rh, area = [int(v) for v in stats[idx]]
            if not (min_area <= area <= max_area and rw >= 4 and rh >= 3):
                continue
            aspect = rw / max(1.0, float(rh))
            if aspect > 18.0 or aspect < 0.06:
                continue
            # Reject huge flat bright surfaces; retain compact text/logo-like
            # components with a modest amount of edge structure.
            component = (labels[y:y+rh, x:x+rw] == idx).astype(np.uint8) * 255
            edge_density = float(np.count_nonzero(component)) / max(1, rw * rh)
            if edge_density > 0.92:
                continue
            pad_x, pad_y = max(3, int(rw * .12)), max(3, int(rh * .20))
            x0, y0 = max(0, x-pad_x), max(0, y-pad_y)
            x1, y1 = min(work.shape[1], x+rw+pad_x), min(work.shape[0], y+rh+pad_y)
            regions.append((x0, y0, x1-x0, y1-y0))

        # Merge nearby components into a single wordmark/logo region.
        merged = []
        for x, y, rw, rh in sorted(regions, key=lambda q: (q[1], q[0])):
            found = None
            for i, (mx, my, mw, mh) in enumerate(merged):
                if x <= mx+mw+max(8, int(mw*.12)) and x+rw >= mx-max(8, int(mw*.12)) and y <= my+mh+max(8, int(mh*.7)) and y+rh >= my-max(8, int(mh*.7)):
                    found = i
                    break
            if found is None:
                merged.append((x, y, rw, rh))
            else:
                mx, my, mw, mh = merged[found]
                nx, ny = min(mx, x), min(my, y)
                merged[found] = (nx, ny, max(mx+mw, x+rw)-nx, max(my+mh, y+rh)-ny)

        if scale < 1.0:
            inv = 1.0 / scale
            merged = [(max(0, int(x*inv)), max(0, int(y*inv)),
                       min(w-int(x*inv), int(rw*inv)), min(h-int(y*inv), int(rh*inv)))
                      for x, y, rw, rh in merged]
        return merged

    def scan_image(self):
        if self.image is None:
            self.status = "Choose an image first."
            return
        try:
            rgb = np.asarray(self.image)
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            boxes = self._candidate_regions(gray, bgr, corner_bias=True)
            h, w = gray.shape[:2]
            mask = np.zeros((h, w), np.uint8)
            # Build the inpaint mask from actual candidate pixels, not filled
            # rectangles. This reduces unnecessary damage to nearby scenery.
            blur = cv2.GaussianBlur(gray, (0, 0), 2.0)
            detail = cv2.absdiff(gray, blur)
            raw = cv2.bitwise_and(cv2.inRange(gray, 178, 255),
                                  cv2.inRange(detail, 0, 65))
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            coloured = cv2.inRange(hsv, np.array([0, 75, 150], np.uint8),
                                   np.array([179, 255, 255], np.uint8))
            raw = cv2.bitwise_or(raw, cv2.bitwise_and(coloured, cv2.inRange(detail, 0, 65)))
            for x, y, bw, bh in boxes:
                x0, y0 = max(0, x), max(0, y)
                x1, y1 = min(w, x+bw), min(h, y+bh)
                if x1 > x0 and y1 > y0:
                    mask[y0:y1, x0:x1] = raw[y0:y1, x0:x1]
            if boxes:
                mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), iterations=1)
            self.mask = mask
            self.image_boxes = boxes
            self.image_scanned = bool(boxes and np.any(mask))
            if not self.image_scanned:
                self.status = "No reliable candidate found. This detector may miss dark or transparent marks."
                self.root.ids.video_preview.set_preview(self.image, [])
                return
            self.root.ids.video_preview.set_preview(self.image, boxes)
            self.status = f"{len(boxes)} possible watermark region(s) found. Review the red boxes before saving."
        except Exception as e:
            self.image_scanned = False
            self.status = f"Image scan failed: {e}"

    def auto_clean_image(self):
        if self.image is None:
            self.status = "Choose an image first."
            return
        self.status = "Scanning image automatically..."
        self.scan_image()
        if self.image_scanned and np.any(self.mask):
            self.status = "Watermark regions detected. Cleaning automatically..."
            Clock.schedule_once(lambda dt: self.repair(), 0.05)

    def repair(self):
        if self.image is None:
            self.status = "Choose an image first."
            return
        if not self.image_scanned or not np.any(self.mask):
            self.status = "Tap SCAN IMAGE first."
            return
        try:
            src = cv2.cvtColor(np.array(self.image), cv2.COLOR_RGB2BGR)
            flag = cv2.INPAINT_NS if self.method == "ns" else cv2.INPAINT_TELEA
            out = cv2.inpaint(src, self.mask, 5, flag)
            self.fixed = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
            self.show(self.fixed)
            self.status = "Repair preview ready. Save PNG when satisfied."
        except Exception as e:
            self.status = f"Repair failed: {e}"

    def save(self):
        if self.fixed is None:
            self.status = "Run Smart Repair first."
            return
        try:
            folder = Path(self.user_data_dir) / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / (Path(self.path).stem + "_repaired.png")
            self.fixed.save(dest, "PNG")
            self.status = f"Saved: {dest}"
        except Exception as e:
            self.status = f"Save failed: {e}"

    # --- VIDEO SELECTION & AUTO CLEAN ---
    def _launch_document_picker(self, mime_type, request_code):
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent()
            intent.setAction(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType(mime_type)
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            PythonActivity.mActivity.startActivityForResult(intent, request_code)
        except Exception as e:
            self.status = f"File picker error: {e}"

    def pick_video(self):
        if self.processing or self.video_importing:
            self.status = "Please wait until the current video task finishes."
            return
        if platform == "android":
            self._launch_document_picker("video/*", self.video_request_code)
        else:
            filechooser.open_file(
                on_selection=self.video_selected,
                filters=["video"],
            )

    def _on_picker_result(self, request_code, result_code, intent):
        if request_code == self.voice_request_code:
            self._handle_voice_result(result_code, intent)
            return
        if request_code not in (self.image_request_code, self.video_request_code):
            return
        try:
            from jnius import autoclass
            Activity = autoclass("android.app.Activity")
            if result_code != Activity.RESULT_OK or intent is None:
                self.set_status("File selection cancelled.")
                return
            uri = intent.getData()
            if uri is None:
                self.set_status("Android returned an empty file URI.")
                return
            uri_text = str(uri.toString())
            if request_code == self.image_request_code:
                self.selected(uri_text)
            else:
                self.video_selected(uri_text)
        except Exception as e:
            self.set_status(f"File selection error: {e}")

    def listen_remove_command(self):
        if self.processing or self.video_importing:
            self.status = "Please wait until the current task finishes."
            return
        if not self.video_path:
            self.status = "Choose a video first, then say REMOVE or हटाओ."
            return
        if platform != "android":
            self.status = "Voice command is available on Android. Say REMOVE or हटाओ."
            return
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                            RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "hi-IN")
            intent.putExtra(RecognizerIntent.EXTRA_PROMPT,
                            "Say REMOVE or हटाओ to clean the detected watermark")
            PythonActivity.mActivity.startActivityForResult(
                intent, self.voice_request_code
            )
            self.status = "Listening... say REMOVE or हटाओ."
        except Exception as e:
            self.status = f"Voice recognition unavailable: {e}"

    def _handle_voice_result(self, result_code, intent):
        try:
            from jnius import autoclass
            Activity = autoclass("android.app.Activity")
            if result_code != Activity.RESULT_OK or intent is None:
                self.status = "Voice command cancelled."
                return
            results = intent.getStringArrayListExtra("android.speech.extra.RESULTS")
            if results is None or results.size() == 0:
                self.status = "No voice command detected. Try again."
                return
            spoken = str(results.get(0)).lower()
            if any(word in spoken for word in
                   ("remove", "clean", "erase", "हटाओ", "हटा", "मिटाओ", "मिटा")):
                self.status = f"Voice command received: {spoken}. Cleaning..."
                self.start_auto_video()
            else:
                self.status = f"Command not recognized: {spoken}. Say REMOVE or हटाओ."
        except Exception as e:
            self.status = f"Voice command error: {e}"

    def video_selected(self, files):
        """Accept either Plyer's list result or a single Android content URI."""
        if not files:
            self.status = "No video was returned by the picker."
            return

        source = files[0] if isinstance(files, (list, tuple)) else files
        if not source:
            self.status = "The selected video path is empty."
            return

        source = str(source)
        self.video_path = None
        self.video_name = None

        if source.startswith("content://"):
            self.video_importing = True
            self.status = "Importing selected video into app storage..."
            threading.Thread(
                target=self._import_video_worker,
                args=(source,),
                daemon=True,
            ).start()
            return

        if not os.path.isfile(source):
            self.status = f"Selected video is not a readable file: {source}"
            return

        self.video_path = source
        self.video_name = Path(source).name
        self.status = (
            f"Video selected: {self.video_name}\nTap AUTO CLEAN VIDEO"
        )

    def _import_video_worker(self, source_uri):
        try:
            local_path, display_name, copied_bytes = self._copy_uri_to_file(
                source_uri, "flowclean_import"
            )
            self.video_path = local_path
            self.video_name = display_name
            size_mb = copied_bytes / (1024.0 * 1024.0)
            self.set_status(
                f"Video ready ({size_mb:.1f} MB): {display_name}\n"
                "Tap AUTO CLEAN VIDEO"
            )
        except Exception as e:
            self.video_path = None
            self.set_status(f"Video import failed: {e}")
        finally:
            self.video_importing = False

    def _copy_uri_to_file(self, source_uri, prefix):
        """Copy a SAF URI via Java NIO channels; return path, name and byte count."""
        if platform != "android" or not source_uri.startswith("content://"):
            if not os.path.isfile(source_uri):
                raise FileNotFoundError(source_uri)
            size = os.path.getsize(source_uri)
            if size <= 0:
                raise RuntimeError("Selected file is empty (0 bytes).")
            return source_uri, Path(source_uri).name, size

        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        OpenableColumns = autoclass("android.provider.OpenableColumns")
        Uri = autoclass("android.net.Uri")
        FileOutputStream = autoclass("java.io.FileOutputStream")
        Channels = autoclass("java.nio.channels.Channels")

        resolver = PythonActivity.mActivity.getContentResolver()
        uri = Uri.parse(source_uri)
        display_name = prefix + (".mp4" if prefix == "flowclean_import" else ".png")
        cursor = None
        try:
            cursor = resolver.query(uri, None, None, None, None)
            if cursor is not None and cursor.moveToFirst():
                index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if index >= 0:
                    candidate = cursor.getString(index)
                    if candidate:
                        display_name = str(candidate)
        finally:
            if cursor is not None:
                cursor.close()

        suffix = Path(display_name).suffix.lower()
        allowed = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif",
                   ".mp4", ".mov", ".mkv", ".avi", ".webm", ".3gp"}
        if suffix not in allowed:
            suffix = ".mp4" if prefix == "flowclean_import" else ".img"

        import_dir = Path(self.user_data_dir) / "imports"
        import_dir.mkdir(parents=True, exist_ok=True)
        destination = import_dir / (prefix + suffix)
        temporary = import_dir / (prefix + suffix + ".part")

        input_stream = None
        fos = None
        source_channel = None
        target_channel = None
        try:
            input_stream = resolver.openInputStream(uri)
            if input_stream is None:
                raise RuntimeError("Android could not open the selected content URI")

            # Transfer through Java NIO channels. This avoids PyJNIus byte[] conversion.
            source_channel = Channels.newChannel(input_stream)
            fos = FileOutputStream(str(temporary))
            target_channel = fos.getChannel()

            copied = 0
            chunk_limit = 8 * 1024 * 1024
            while True:
                transferred = target_channel.transferFrom(
                    source_channel, copied, chunk_limit
                )
                if transferred <= 0:
                    break
                copied += int(transferred)

            target_channel.force(True)
        except Exception as e:
            try:
                if temporary.exists():
                    temporary.unlink()
            except Exception:
                pass
            raise RuntimeError(f"Android URI copy failed: {e}")
        finally:
            if target_channel is not None:
                try:
                    target_channel.close()
                except Exception:
                    pass
            if source_channel is not None:
                try:
                    source_channel.close()
                except Exception:
                    pass
            if fos is not None:
                try:
                    fos.close()
                except Exception:
                    pass
            if input_stream is not None:
                try:
                    input_stream.close()
                except Exception:
                    pass

        copied_bytes = temporary.stat().st_size if temporary.exists() else 0
        if copied_bytes <= 0:
            if temporary.exists():
                temporary.unlink()
            raise RuntimeError("Android copied 0 bytes. The selected file is empty or unreadable.")

        temporary.replace(destination)
        return str(destination), display_name, copied_bytes

    def preview_video_mark(self):
        if self.video_importing or self.processing or self.video_detecting:
            self.status = "Please wait for the current video task."
            return
        if not self.video_path or not os.path.isfile(self.video_path):
            self.status = "Choose a video first."
            return
        self.video_detecting = True
        self.status = "Scanning video for watermark/logo..."
        threading.Thread(target=self._preview_video_worker, daemon=True).start()

    def _preview_video_worker(self):
        cap = None
        try:
            cap = cv2.VideoCapture(str(self.video_path))
            if not cap.isOpened():
                raise RuntimeError("Cannot open selected video for preview.")
            ok, frame = cap.read()
            if not ok or frame is None:
                raise RuntimeError("Cannot decode a preview frame.")
            height, width = frame.shape[:2]
            total = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
            mask = self.video_mask
            if mask is None or mask.shape != (height, width):
                mask = self._detect_corner_mask(cap, width, height, total)
            if not np.any(mask):
                raise RuntimeError("No stable watermark candidate detected.")
            count, labels, stats, _ = cv2.connectedComponentsWithStats(
                (mask > 0).astype(np.uint8), connectivity=8
            )
            boxes = []
            for idx in range(1, count):
                x, y, w, h, area = [int(v) for v in stats[idx]]
                if area >= 12:
                    boxes.append((x, y, w, h))
            # A small preview image is shown with red boxes around candidates.
            preview = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            Clock.schedule_once(
                lambda dt: self._show_video_preview(preview, boxes), 0
            )
            self.video_mask = mask
            self.video_preview_frame = frame
            self.video_boxes = boxes
            self.set_status(
                f"Detected {len(boxes)} watermark candidate region(s). "
                "Red boxes show the areas to be cleaned. Tap AUTO CLEAN VIDEO to remove."
            )
        except Exception as e:
            self.set_status(f"Preview error: {e}")
        finally:
            if cap is not None:
                cap.release()
            self.video_detecting = False

    def _show_video_preview(self, preview, boxes):
        self.root.ids.video_preview.set_preview(preview, boxes)

    def start_auto_video(self):
        if self.processing:
            self.status = "Video is already processing..."
            return
        if self.video_importing:
            self.status = "Please wait: video is still importing..."
            return
        if not self.video_path:
            self.status = "Choose a video first."
            return
        if not os.path.isfile(self.video_path):
            self.status = "Imported video file is missing. Choose it again."
            return

        self.processing = True
        self.status = "Detecting static bright region..."
        threading.Thread(target=self._process_video_worker, daemon=True).start()

    def _detect_corner_mask(self, cap, width, height, total_frames):
        """
        Flow/Gemini visible sparkle detector.
        Searches the lower-right overlay zone used by the visible Gemini/Flow
        mark. Temporal consensus suppresses moving scene detail; the returned
        mask remains small so inpainting does not erase a large corner patch.
        """
        sample_count = min(32, max(12, total_frames if total_frames > 0 else 24))
        if total_frames > 0:
            indices = np.linspace(0, max(0, total_frames - 1), sample_count, dtype=int)
        else:
            indices = np.arange(sample_count, dtype=int)

        scale = min(1.0, 960.0 / float(max(width, height)))
        sw = max(1, int(width * scale))
        sh = max(1, int(height * scale))
        x0 = int(sw * 0.72)
        y0 = int(sh * 0.70)
        samples = []
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
            if scale < 1.0:
                frame = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            samples.append(gray[y0:sh, x0:sw])

        if len(samples) < 6:
            return np.zeros((height, width), np.uint8)

        stack = np.stack(samples, axis=0).astype(np.float32)
        mean_val = np.mean(stack, axis=0)
        std_val = np.std(stack, axis=0)
        median_val = np.median(stack, axis=0).astype(np.uint8)

        # A fixed white sparkle stays bright at the same pixels across frames.
        # The slightly relaxed variance threshold tolerates video compression.
        stable_bright = (mean_val >= 172.0) & (std_val <= 28.0)
        blur = cv2.GaussianBlur(median_val, (0, 0), 1.35)
        local_edges = cv2.absdiff(median_val, blur)
        edge_pixels = cv2.inRange(local_edges, 2, 78) > 0
        candidate = (stable_bright & edge_pixels).astype(np.uint8) * 255

        # Keep only compact glyph/icon-sized components in the watermark zone.
        candidate = cv2.morphologyEx(
            candidate, cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1
        )
        count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, 8)
        roi_h, roi_w = candidate.shape[:2]
        roi_area = float(roi_w * roi_h)
        min_area = max(4, int(roi_area * 0.000025))
        max_area = max(min_area + 1, int(roi_area * 0.018))
        roi_mask = np.zeros((roi_h, roi_w), np.uint8)

        for label in range(1, count):
            x, y, rw, rh, area = [int(v) for v in stats[label]]
            aspect = rw / max(1.0, float(rh))
            if min_area <= area <= max_area and 2 <= rw <= roi_w * 0.30 and 2 <= rh <= roi_h * 0.30 and 0.20 <= aspect <= 5.0:
                roi_mask[labels == label] = 255

        if not np.any(roi_mask):
            return np.zeros((height, width), np.uint8)

        small_mask = np.zeros((sh, sw), np.uint8)
        small_mask[y0:sh, x0:sw] = roi_mask
        small_mask = cv2.dilate(
            small_mask,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
            iterations=2
        )
        full_mask = cv2.resize(
            small_mask, (width, height), interpolation=cv2.INTER_NEAREST
        )
        full_mask = cv2.dilate(
            full_mask,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)),
            iterations=1
        )
        return full_mask

    def _export_video_to_gallery(self, source_path, display_name):
        """Best-effort MediaStore export on Android 10+ using Java NIO channels."""
        if platform != "android":
            return None

        from jnius import autoclass
        BuildVersion = autoclass("android.os.Build$VERSION")
        if int(BuildVersion.SDK_INT) < 29:
            return None

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        ContentValues = autoclass("android.content.ContentValues")
        MediaVideo = autoclass("android.provider.MediaStore$Video$Media")
        FileInputStream = autoclass("java.io.FileInputStream")
        Channels = autoclass("java.nio.channels.Channels")
        ByteBuffer = autoclass("java.nio.ByteBuffer")

        resolver = PythonActivity.mActivity.getContentResolver()
        values = ContentValues()
        values.put("_display_name", str(display_name))
        values.put("mime_type", "video/mp4")
        values.put("relative_path", "Movies/FlowCleanAI")
        values.put("is_pending", 1)

        collection = MediaVideo.getContentUri("external")
        item_uri = resolver.insert(collection, values)
        if item_uri is None:
            raise RuntimeError("MediaStore could not create Gallery entry")

        input_stream = None
        output_stream = None
        source_channel = None
        target_channel = None
        try:
            input_stream = FileInputStream(str(source_path))
            output_stream = resolver.openOutputStream(item_uri, "w")
            if output_stream is None:
                raise RuntimeError("MediaStore output stream unavailable")
            source_channel = Channels.newChannel(input_stream)
            target_channel = Channels.newChannel(output_stream)
            buffer = ByteBuffer.allocate(65536)
            copied = 0

            while True:
                count = source_channel.read(buffer)
                if count == -1:
                    break
                if count == 0:
                    continue
                buffer.flip()
                while buffer.hasRemaining():
                    copied += int(target_channel.write(buffer))
                buffer.clear()

            if copied <= 0:
                raise RuntimeError("Gallery export copied 0 bytes")

        except Exception:
            try:
                resolver.delete(item_uri, None, None)
            except Exception:
                pass
            raise
        finally:
            if target_channel is not None:
                try:
                    target_channel.close()
                except Exception:
                    pass
            if source_channel is not None:
                try:
                    source_channel.close()
                except Exception:
                    pass
            if output_stream is not None:
                try:
                    output_stream.close()
                except Exception:
                    pass
            if input_stream is not None:
                try:
                    input_stream.close()
                except Exception:
                    pass

        ready = ContentValues()
        ready.put("is_pending", 0)
        resolver.update(item_uri, ready, None, None)
        return str(item_uri.toString())

    def _encode_video_android(self, next_frame, destination, width, height, fps):
        """Encode BGR frames as MP4/H.264 with Android's native MediaCodec."""
        from jnius import autoclass
        MediaCodec = autoclass("android.media.MediaCodec")
        MediaFormat = autoclass("android.media.MediaFormat")
        MediaMuxer = autoclass("android.media.MediaMuxer")
        BufferInfo = autoclass("android.media.MediaCodec$BufferInfo")
        CodecCapabilities = autoclass("android.media.MediaCodecInfo$CodecCapabilities")
        mime = "video/avc"
        fmt = MediaFormat.createVideoFormat(mime, int(width), int(height))
        fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                       CodecCapabilities.COLOR_FormatYUV420Planar)
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,
                       max(800000, int(width * height * fps * 0.10)))
        fmt.setInteger(MediaFormat.KEY_FRAME_RATE, int(max(1, round(fps))))
        fmt.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2)
        codec = None
        muxer = None
        muxer_started = False
        frame_count = 0
        try:
            codec = MediaCodec.createEncoderByType(mime)
            codec.configure(fmt, None, None, MediaCodec.CONFIGURE_FLAG_ENCODE)
            codec.start()
            muxer = MediaMuxer(str(destination), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            info = BufferInfo()
            input_done = False
            output_done = False
            while not output_done:
                if not input_done:
                    input_index = codec.dequeueInputBuffer(10000)
                    if input_index >= 0:
                        input_buffer = codec.getInputBuffer(input_index)
                        input_buffer.clear()
                        ok, frame = next_frame()
                        if ok and frame is not None:
                            yuv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
                            raw = yuv.tobytes()
                            if len(raw) > input_buffer.capacity():
                                raise RuntimeError("Encoded frame exceeds Android codec input buffer capacity.")
                            signed = [v if v < 128 else v - 256 for v in raw]
                            # PyJNIus automatically converts a Python integer sequence to Java byte[].
                            # Values are signed to preserve the raw YUV byte bit patterns.
                            input_buffer.put(signed)
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, len(raw), pts, 0)
                            frame_count += 1
                        else:
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, 0, pts,
                                                   MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            input_done = True

                output_index = codec.dequeueOutputBuffer(info, 10000)
                if output_index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED:
                    track = muxer.addTrack(codec.getOutputFormat())
                    muxer.start()
                    muxer_started = True
                elif output_index >= 0:
                    output_buffer = codec.getOutputBuffer(output_index)
                    if info.size > 0 and muxer_started:
                        output_buffer.position(info.offset)
                        output_buffer.limit(info.offset + info.size)
                        muxer.writeSampleData(track, output_buffer, info)
                    flags = info.flags
                    codec.releaseOutputBuffer(output_index, False)
                    if flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM:
                        output_done = True
            if frame_count == 0 or not muxer_started:
                raise RuntimeError("Android H.264 encoder did not produce video output")
        finally:
            if codec is not None:
                try:
                    codec.stop()
                except Exception:
                    pass
                codec.release()
            if muxer is not None:
                if muxer_started:
                    try:
                        muxer.stop()
                    except Exception:
                        pass
                muxer.release()

    def _process_video_worker(self):
        cap = None
        out = None
        try:
            video_file = str(Path(self.video_path).resolve())
            if not os.path.isfile(video_file):
                raise FileNotFoundError(video_file)

            video_size = os.path.getsize(video_file)
            if video_size <= 0:
                raise RuntimeError("Copied video is empty (0 bytes). Select it again.")
            size_mb = video_size / (1024.0 * 1024.0)
            self.set_status(f"Checking video ({size_mb:.1f} MB)...")

            cap = cv2.VideoCapture(video_file)
            if not cap.isOpened():
                raise RuntimeError(
                    f"OpenCV cannot decode copied video ({size_mb:.1f} MB). "
                    "The file was copied but its codec/container may be unsupported."
                )

            # Some Android OpenCV/codec combinations report 0x0 metadata even
            # though frames can be decoded. Trust the first decoded frame instead.
            reported_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            reported_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if not np.isfinite(fps) or fps < 1.0 or fps > 120.0:
                fps = 24.0
            total = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))

            ok, first_frame = cap.read()
            if not ok or first_frame is None or first_frame.ndim < 2:
                raise RuntimeError(
                    "OpenCV opened the file but could not decode its first frame. "
                    f"Reported dimensions: {reported_width}x{reported_height}. "
                    "Try a standard MP4/H.264 video."
                )

            height, width = first_frame.shape[:2]
            if width < 2 or height < 2:
                raise RuntimeError(
                    f"Decoded frame is too small: {width}x{height}."
                )

            # MP4 encoders commonly require even frame dimensions.
            output_width = width - (width % 2)
            output_height = height - (height % 2)
            if output_width < 2 or output_height < 2:
                raise RuntimeError(f"Unsupported frame dimensions: {width}x{height}.")

            mask = self._detect_corner_mask(cap, width, height, total)
            if not np.any(mask):
                self.set_status("No reliable persistent watermark candidate found in sampled frames.")
                return

            # Show the user what the automatic detector is about to remove.
            n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
            preview_boxes = []
            for label in range(1, n_labels):
                bx, by, bw, bh, area = [int(v) for v in stats[label]]
                if area >= max(12, int(width * height * 0.00001)):
                    preview_boxes.append((bx, by, bw, bh))
            preview = Image.fromarray(cv2.cvtColor(first_frame, cv2.COLOR_BGR2RGB))
            Clock.schedule_once(
                lambda dt, im=preview, boxes=preview_boxes: self._show_video_preview(im, boxes), 0
            )

            folder = Path(self.user_data_dir) / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            source_name = self.video_name or Path(video_file).name
            dest = folder / (Path(source_name).stem + "_cleaned.mp4")

            flag = cv2.INPAINT_NS if self.method == "ns" else cv2.INPAINT_TELEA

            # OpenCV Android builds commonly ship without an MP4 writer.
            # Use Android MediaCodec on-device instead of relying on mp4v.
            cap.set(cv2.CAP_PROP_POS_FRAMES, 1)
            pending = [first_frame]
            def next_clean_frame():
                if pending:
                    frame_now = pending.pop()
                    ok_now = True
                else:
                    ok_now, frame_now = cap.read()
                if not ok_now or frame_now is None:
                    return False, None
                if frame_now.shape[1] != width or frame_now.shape[0] != height:
                    frame_now = cv2.resize(frame_now, (width, height), interpolation=cv2.INTER_AREA)
                frame_now = frame_now[:output_height, :output_width]
                return True, cv2.inpaint(
                    frame_now, mask[:output_height, :output_width], 5, flag
                )

            if platform == "android":
                self._encode_video_android(
                    next_clean_frame, dest, output_width, output_height, fps
                )
                done = 1
            else:
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                out = cv2.VideoWriter(
                    str(dest), fourcc, fps, (output_width, output_height)
                )
                if not out.isOpened():
                    raise RuntimeError("OpenCV could not create the output MP4 on this device.")
                done = 0
                while True:
                    ok_frame, clean_frame = next_clean_frame()
                    if not ok_frame:
                        break
                    out.write(clean_frame)
                    done += 1
                out.release()
                out = None

            # Finalize the MP4 before any Gallery read/copy operation.
            if out is not None:
                out.release()
                out = None
            cap.release()
            cap = None

            if not dest.exists() or dest.stat().st_size <= 0:
                raise RuntimeError("Processed output MP4 is empty.")

            gallery_message = "Saved in app-private exports."
            if platform == "android":
                try:
                    gallery_uri = self._export_video_to_gallery(dest, dest.name)
                    if gallery_uri:
                        gallery_message = "Also exported to Gallery: Movies/FlowCleanAI."
                    else:
                        gallery_message = (
                            "Gallery export unavailable on this Android version; "
                            "saved in app-private exports."
                        )
                except Exception as export_error:
                    gallery_message = (
                        "Gallery export failed; private copy is safe: "
                        + str(export_error)
                    )

            self.set_status(
                f"Video saved (no audio): {dest.name}\n"
                f"{gallery_message}\nPrivate file: {dest}"
            )
        except Exception as e:
            self.set_status(f"Video error: {e}")
        finally:
            if cap is not None:
                cap.release()
            if out is not None:
                out.release()
            self.processing = False


if __name__ == "__main__":
    SmartInpainting().run()
. Accessing it as
        # MediaCodecInfo.CodecCapabilities raises the exact AttributeError seen
        # on the user's Android phone.
        fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                       CodecCapabilities.COLOR_FormatYUV420Planar)
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,
                       max(800000, int(width * height * fps * 0.10)))
        fmt.setInteger(MediaFormat.KEY_FRAME_RATE, int(max(1, round(fps))))
        fmt.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2)
        codec = None
        muxer = None
        muxer_started = False
        frame_count = 0
        try:
            codec = MediaCodec.createEncoderByType(mime)
            codec.configure(fmt, None, None, MediaCodec.CONFIGURE_FLAG_ENCODE)
            codec.start()
            muxer = MediaMuxer(str(destination), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            info = BufferInfo()
            input_done = False
            output_done = False
            while not output_done:
                if not input_done:
                    input_index = codec.dequeueInputBuffer(10000)
                    if input_index >= 0:
                        input_buffer = codec.getInputBuffer(input_index)
                        input_buffer.clear()
                        ok, frame = next_frame()
                        if ok and frame is not None:
                            yuv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
                            raw = yuv.tobytes()
                            if len(raw) > input_buffer.capacity():
                                raise RuntimeError("Encoded frame exceeds Android codec input buffer capacity.")
                            signed = [v if v < 128 else v - 256 for v in raw]
                            # PyJNIus automatically converts a Python integer sequence to Java byte[].
                            # Values are signed to preserve the raw YUV byte bit patterns.
                            input_buffer.put(signed)
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, len(raw), pts, 0)
                            frame_count += 1
                        else:
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, 0, pts,
                                                   MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            input_done = True

                output_index = codec.dequeueOutputBuffer(info, 10000)
                if output_index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED:
                    track = muxer.addTrack(codec.getOutputFormat())
                    muxer.start()
                    muxer_started = True
                elif output_index >= 0:
                    output_buffer = codec.getOutputBuffer(output_index)
                    if info.size > 0 and muxer_started:
                        output_buffer.position(info.offset)
                        output_buffer.limit(info.offset + info.size)
                        muxer.writeSampleData(track, output_buffer, info)
                    flags = info.flags
                    codec.releaseOutputBuffer(output_index, False)
                    if flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM:
                        output_done = True
            if frame_count == 0 or not muxer_started:
                raise RuntimeError("Android H.264 encoder did not produce video output")
        finally:
            if codec is not None:
                try:
                    codec.stop()
                except Exception:
                    pass
                codec.release()
            if muxer is not None:
                if muxer_started:
                    try:
                        muxer.stop()
                    except Exception:
                        pass
                muxer.release()

    def _process_video_worker(self):
        cap = None
        out = None
        try:
            video_file = str(Path(self.video_path).resolve())
            if not os.path.isfile(video_file):
                raise FileNotFoundError(video_file)

            video_size = os.path.getsize(video_file)
            if video_size <= 0:
                raise RuntimeError("Copied video is empty (0 bytes). Select it again.")
            size_mb = video_size / (1024.0 * 1024.0)
            self.set_status(f"Checking video ({size_mb:.1f} MB)...")

            cap = cv2.VideoCapture(video_file)
            if not cap.isOpened():
                raise RuntimeError(
                    f"OpenCV cannot decode copied video ({size_mb:.1f} MB). "
                    "The file was copied but its codec/container may be unsupported."
                )

            # Some Android OpenCV/codec combinations report 0x0 metadata even
            # though frames can be decoded. Trust the first decoded frame instead.
            reported_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            reported_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if not np.isfinite(fps) or fps < 1.0 or fps > 120.0:
                fps = 24.0
            total = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))

            ok, first_frame = cap.read()
            if not ok or first_frame is None or first_frame.ndim < 2:
                raise RuntimeError(
                    "OpenCV opened the file but could not decode its first frame. "
                    f"Reported dimensions: {reported_width}x{reported_height}. "
                    "Try a standard MP4/H.264 video."
                )

            height, width = first_frame.shape[:2]
            if width < 2 or height < 2:
                raise RuntimeError(
                    f"Decoded frame is too small: {width}x{height}."
                )

            # MP4 encoders commonly require even frame dimensions.
            output_width = width - (width % 2)
            output_height = height - (height % 2)
            if output_width < 2 or output_height < 2:
                raise RuntimeError(f"Unsupported frame dimensions: {width}x{height}.")

            mask = self._detect_corner_mask(cap, width, height, total)
            if not np.any(mask):
                self.set_status("No reliable persistent watermark candidate found in sampled frames.")
                return

            # Show the user what the automatic detector is about to remove.
            n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
            preview_boxes = []
            for label in range(1, n_labels):
                bx, by, bw, bh, area = [int(v) for v in stats[label]]
                if area >= max(12, int(width * height * 0.00001)):
                    preview_boxes.append((bx, by, bw, bh))
            preview = Image.fromarray(cv2.cvtColor(first_frame, cv2.COLOR_BGR2RGB))
            Clock.schedule_once(
                lambda dt, im=preview, boxes=preview_boxes: self._show_video_preview(im, boxes), 0
            )

            folder = Path(self.user_data_dir) / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            source_name = self.video_name or Path(video_file).name
            dest = folder / (Path(source_name).stem + "_cleaned.mp4")

            flag = cv2.INPAINT_NS if self.method == "ns" else cv2.INPAINT_TELEA

            # OpenCV Android builds commonly ship without an MP4 writer.
            # Use Android MediaCodec on-device instead of relying on mp4v.
            cap.set(cv2.CAP_PROP_POS_FRAMES, 1)
            pending = [first_frame]
            def next_clean_frame():
                if pending:
                    frame_now = pending.pop()
                    ok_now = True
                else:
                    ok_now, frame_now = cap.read()
                if not ok_now or frame_now is None:
                    return False, None
                if frame_now.shape[1] != width or frame_now.shape[0] != height:
                    frame_now = cv2.resize(frame_now, (width, height), interpolation=cv2.INTER_AREA)
                frame_now = frame_now[:output_height, :output_width]
                return True, cv2.inpaint(
                    frame_now, mask[:output_height, :output_width], 5, flag
                )

            if platform == "android":
                self._encode_video_android(
                    next_clean_frame, dest, output_width, output_height, fps
                )
                done = 1
            else:
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                out = cv2.VideoWriter(
                    str(dest), fourcc, fps, (output_width, output_height)
                )
                if not out.isOpened():
                    raise RuntimeError("OpenCV could not create the output MP4 on this device.")
                done = 0
                while True:
                    ok_frame, clean_frame = next_clean_frame()
                    if not ok_frame:
                        break
                    out.write(clean_frame)
                    done += 1
                out.release()
                out = None

            # Finalize the MP4 before any Gallery read/copy operation.
            if out is not None:
                out.release()
                out = None
            cap.release()
            cap = None

            if not dest.exists() or dest.stat().st_size <= 0:
                raise RuntimeError("Processed output MP4 is empty.")

            gallery_message = "Saved in app-private exports."
            if platform == "android":
                try:
                    gallery_uri = self._export_video_to_gallery(dest, dest.name)
                    if gallery_uri:
                        gallery_message = "Also exported to Gallery: Movies/FlowCleanAI."
                    else:
                        gallery_message = (
                            "Gallery export unavailable on this Android version; "
                            "saved in app-private exports."
                        )
                except Exception as export_error:
                    gallery_message = (
                        "Gallery export failed; private copy is safe: "
                        + str(export_error)
                    )

            self.set_status(
                f"Video saved (no audio): {dest.name}\n"
                f"{gallery_message}\nPrivate file: {dest}"
            )
        except Exception as e:
            self.set_status(f"Video error: {e}")
        finally:
            if cap is not None:
                cap.release()
            if out is not None:
                out.release()
            self.processing = False


if __name__ == "__main__":
    SmartInpainting().run()
 notation.
        fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                       CodecCapabilities.COLOR_FormatYUV420Planar)
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,
                       max(800000, int(width * height * fps * 0.10)))
        fmt.setInteger(MediaFormat.KEY_FRAME_RATE, int(max(1, round(fps))))
        fmt.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2)
        codec = None
        muxer = None
        muxer_started = False
        frame_count = 0
        try:
            codec = MediaCodec.createEncoderByType(mime)
            codec.configure(fmt, None, None, MediaCodec.CONFIGURE_FLAG_ENCODE)
            codec.start()
            muxer = MediaMuxer(str(destination), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            info = BufferInfo()
            input_done = False
            output_done = False
            while not output_done:
                if not input_done:
                    input_index = codec.dequeueInputBuffer(10000)
                    if input_index >= 0:
                        input_buffer = codec.getInputBuffer(input_index)
                        input_buffer.clear()
                        ok, frame = next_frame()
                        if ok and frame is not None:
                            yuv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
                            raw = yuv.tobytes()
                            if len(raw) > input_buffer.capacity():
                                raise RuntimeError("Encoded frame exceeds Android codec input buffer capacity.")
                            signed = [v if v < 128 else v - 256 for v in raw]
                            # PyJNIus automatically converts a Python integer sequence to Java byte[].
                            # Values are signed to preserve the raw YUV byte bit patterns.
                            input_buffer.put(signed)
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, len(raw), pts, 0)
                            frame_count += 1
                        else:
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, 0, pts,
                                                   MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            input_done = True

                output_index = codec.dequeueOutputBuffer(info, 10000)
                if output_index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED:
                    track = muxer.addTrack(codec.getOutputFormat())
                    muxer.start()
                    muxer_started = True
                elif output_index >= 0:
                    output_buffer = codec.getOutputBuffer(output_index)
                    if info.size > 0 and muxer_started:
                        output_buffer.position(info.offset)
                        output_buffer.limit(info.offset + info.size)
                        muxer.writeSampleData(track, output_buffer, info)
                    flags = info.flags
                    codec.releaseOutputBuffer(output_index, False)
                    if flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM:
                        output_done = True
            if frame_count == 0 or not muxer_started:
                raise RuntimeError("Android H.264 encoder did not produce video output")
        finally:
            if codec is not None:
                try:
                    codec.stop()
                except Exception:
                    pass
                codec.release()
            if muxer is not None:
                if muxer_started:
                    try:
                        muxer.stop()
                    except Exception:
                        pass
                muxer.release()

    def _process_video_worker(self):
        cap = None
        out = None
        try:
            video_file = str(Path(self.video_path).resolve())
            if not os.path.isfile(video_file):
                raise FileNotFoundError(video_file)

            video_size = os.path.getsize(video_file)
            if video_size <= 0:
                raise RuntimeError("Copied video is empty (0 bytes). Select it again.")
            size_mb = video_size / (1024.0 * 1024.0)
            self.set_status(f"Checking video ({size_mb:.1f} MB)...")

            cap = cv2.VideoCapture(video_file)
            if not cap.isOpened():
                raise RuntimeError(
                    f"OpenCV cannot decode copied video ({size_mb:.1f} MB). "
                    "The file was copied but its codec/container may be unsupported."
                )

            # Some Android OpenCV/codec combinations report 0x0 metadata even
            # though frames can be decoded. Trust the first decoded frame instead.
            reported_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            reported_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if not np.isfinite(fps) or fps < 1.0 or fps > 120.0:
                fps = 24.0
            total = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))

            ok, first_frame = cap.read()
            if not ok or first_frame is None or first_frame.ndim < 2:
                raise RuntimeError(
                    "OpenCV opened the file but could not decode its first frame. "
                    f"Reported dimensions: {reported_width}x{reported_height}. "
                    "Try a standard MP4/H.264 video."
                )

            height, width = first_frame.shape[:2]
            if width < 2 or height < 2:
                raise RuntimeError(
                    f"Decoded frame is too small: {width}x{height}."
                )

            # MP4 encoders commonly require even frame dimensions.
            output_width = width - (width % 2)
            output_height = height - (height % 2)
            if output_width < 2 or output_height < 2:
                raise RuntimeError(f"Unsupported frame dimensions: {width}x{height}.")

            mask = self._detect_corner_mask(cap, width, height, total)
            if not np.any(mask):
                self.set_status("No reliable persistent watermark candidate found in sampled frames.")
                return

            # Show the user what the automatic detector is about to remove.
            n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
            preview_boxes = []
            for label in range(1, n_labels):
                bx, by, bw, bh, area = [int(v) for v in stats[label]]
                if area >= max(12, int(width * height * 0.00001)):
                    preview_boxes.append((bx, by, bw, bh))
            preview = Image.fromarray(cv2.cvtColor(first_frame, cv2.COLOR_BGR2RGB))
            Clock.schedule_once(
                lambda dt, im=preview, boxes=preview_boxes: self._show_video_preview(im, boxes), 0
            )

            folder = Path(self.user_data_dir) / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            source_name = self.video_name or Path(video_file).name
            dest = folder / (Path(source_name).stem + "_cleaned.mp4")

            flag = cv2.INPAINT_NS if self.method == "ns" else cv2.INPAINT_TELEA

            # OpenCV Android builds commonly ship without an MP4 writer.
            # Use Android MediaCodec on-device instead of relying on mp4v.
            cap.set(cv2.CAP_PROP_POS_FRAMES, 1)
            pending = [first_frame]
            def next_clean_frame():
                if pending:
                    frame_now = pending.pop()
                    ok_now = True
                else:
                    ok_now, frame_now = cap.read()
                if not ok_now or frame_now is None:
                    return False, None
                if frame_now.shape[1] != width or frame_now.shape[0] != height:
                    frame_now = cv2.resize(frame_now, (width, height), interpolation=cv2.INTER_AREA)
                frame_now = frame_now[:output_height, :output_width]
                return True, cv2.inpaint(
                    frame_now, mask[:output_height, :output_width], 5, flag
                )

            if platform == "android":
                self._encode_video_android(
                    next_clean_frame, dest, output_width, output_height, fps
                )
                done = 1
            else:
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                out = cv2.VideoWriter(
                    str(dest), fourcc, fps, (output_width, output_height)
                )
                if not out.isOpened():
                    raise RuntimeError("OpenCV could not create the output MP4 on this device.")
                done = 0
                while True:
                    ok_frame, clean_frame = next_clean_frame()
                    if not ok_frame:
                        break
                    out.write(clean_frame)
                    done += 1
                out.release()
                out = None

            # Finalize the MP4 before any Gallery read/copy operation.
            if out is not None:
                out.release()
                out = None
            cap.release()
            cap = None

            if not dest.exists() or dest.stat().st_size <= 0:
                raise RuntimeError("Processed output MP4 is empty.")

            gallery_message = "Saved in app-private exports."
            if platform == "android":
                try:
                    gallery_uri = self._export_video_to_gallery(dest, dest.name)
                    if gallery_uri:
                        gallery_message = "Also exported to Gallery: Movies/FlowCleanAI."
                    else:
                        gallery_message = (
                            "Gallery export unavailable on this Android version; "
                            "saved in app-private exports."
                        )
                except Exception as export_error:
                    gallery_message = (
                        "Gallery export failed; private copy is safe: "
                        + str(export_error)
                    )

            self.set_status(
                f"Video saved (no audio): {dest.name}\n"
                f"{gallery_message}\nPrivate file: {dest}"
            )
        except Exception as e:
            self.set_status(f"Video error: {e}")
        finally:
            if cap is not None:
                cap.release()
            if out is not None:
                out.release()
            self.processing = False


if __name__ == "__main__":
    SmartInpainting().run()
. Accessing it as
        # MediaCodecInfo.CodecCapabilities raises the exact AttributeError seen
        # on the user's Android phone.
        fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                       CodecCapabilities.COLOR_FormatYUV420Planar)
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,
                       max(800000, int(width * height * fps * 0.10)))
        fmt.setInteger(MediaFormat.KEY_FRAME_RATE, int(max(1, round(fps))))
        fmt.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2)
        codec = None
        muxer = None
        muxer_started = False
        frame_count = 0
        try:
            codec = MediaCodec.createEncoderByType(mime)
            codec.configure(fmt, None, None, MediaCodec.CONFIGURE_FLAG_ENCODE)
            codec.start()
            muxer = MediaMuxer(str(destination), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            info = BufferInfo()
            input_done = False
            output_done = False
            while not output_done:
                if not input_done:
                    input_index = codec.dequeueInputBuffer(10000)
                    if input_index >= 0:
                        input_buffer = codec.getInputBuffer(input_index)
                        input_buffer.clear()
                        ok, frame = next_frame()
                        if ok and frame is not None:
                            yuv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
                            raw = yuv.tobytes()
                            if len(raw) > input_buffer.capacity():
                                raise RuntimeError("Encoded frame exceeds Android codec input buffer capacity.")
                            signed = [v if v < 128 else v - 256 for v in raw]
                            # PyJNIus automatically converts a Python integer sequence to Java byte[].
                            # Values are signed to preserve the raw YUV byte bit patterns.
                            input_buffer.put(signed)
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, len(raw), pts, 0)
                            frame_count += 1
                        else:
                            pts = int(frame_count * 1000000.0 / max(1.0, float(fps)))
                            codec.queueInputBuffer(input_index, 0, 0, pts,
                                                   MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            input_done = True

                output_index = codec.dequeueOutputBuffer(info, 10000)
                if output_index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED:
                    track = muxer.addTrack(codec.getOutputFormat())
                    muxer.start()
                    muxer_started = True
                elif output_index >= 0:
                    output_buffer = codec.getOutputBuffer(output_index)
                    if info.size > 0 and muxer_started:
                        output_buffer.position(info.offset)
                        output_buffer.limit(info.offset + info.size)
                        muxer.writeSampleData(track, output_buffer, info)
                    flags = info.flags
                    codec.releaseOutputBuffer(output_index, False)
                    if flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM:
                        output_done = True
            if frame_count == 0 or not muxer_started:
                raise RuntimeError("Android H.264 encoder did not produce video output")
        finally:
            if codec is not None:
                try:
                    codec.stop()
                except Exception:
                    pass
                codec.release()
            if muxer is not None:
                if muxer_started:
                    try:
                        muxer.stop()
                    except Exception:
                        pass
                muxer.release()

    def _process_video_worker(self):
        cap = None
        out = None
        try:
            video_file = str(Path(self.video_path).resolve())
            if not os.path.isfile(video_file):
                raise FileNotFoundError(video_file)

            video_size = os.path.getsize(video_file)
            if video_size <= 0:
                raise RuntimeError("Copied video is empty (0 bytes). Select it again.")
            size_mb = video_size / (1024.0 * 1024.0)
            self.set_status(f"Checking video ({size_mb:.1f} MB)...")

            cap = cv2.VideoCapture(video_file)
            if not cap.isOpened():
                raise RuntimeError(
                    f"OpenCV cannot decode copied video ({size_mb:.1f} MB). "
                    "The file was copied but its codec/container may be unsupported."
                )

            # Some Android OpenCV/codec combinations report 0x0 metadata even
            # though frames can be decoded. Trust the first decoded frame instead.
            reported_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            reported_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if not np.isfinite(fps) or fps < 1.0 or fps > 120.0:
                fps = 24.0
            total = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))

            ok, first_frame = cap.read()
            if not ok or first_frame is None or first_frame.ndim < 2:
                raise RuntimeError(
                    "OpenCV opened the file but could not decode its first frame. "
                    f"Reported dimensions: {reported_width}x{reported_height}. "
                    "Try a standard MP4/H.264 video."
                )

            height, width = first_frame.shape[:2]
            if width < 2 or height < 2:
                raise RuntimeError(
                    f"Decoded frame is too small: {width}x{height}."
                )

            # MP4 encoders commonly require even frame dimensions.
            output_width = width - (width % 2)
            output_height = height - (height % 2)
            if output_width < 2 or output_height < 2:
                raise RuntimeError(f"Unsupported frame dimensions: {width}x{height}.")

            mask = self._detect_corner_mask(cap, width, height, total)
            if not np.any(mask):
                self.set_status("No reliable persistent watermark candidate found in sampled frames.")
                return

            # Show the user what the automatic detector is about to remove.
            n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
            preview_boxes = []
            for label in range(1, n_labels):
                bx, by, bw, bh, area = [int(v) for v in stats[label]]
                if area >= max(12, int(width * height * 0.00001)):
                    preview_boxes.append((bx, by, bw, bh))
            preview = Image.fromarray(cv2.cvtColor(first_frame, cv2.COLOR_BGR2RGB))
            Clock.schedule_once(
                lambda dt, im=preview, boxes=preview_boxes: self._show_video_preview(im, boxes), 0
            )

            folder = Path(self.user_data_dir) / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            source_name = self.video_name or Path(video_file).name
            dest = folder / (Path(source_name).stem + "_cleaned.mp4")

            flag = cv2.INPAINT_NS if self.method == "ns" else cv2.INPAINT_TELEA

            # OpenCV Android builds commonly ship without an MP4 writer.
            # Use Android MediaCodec on-device instead of relying on mp4v.
            cap.set(cv2.CAP_PROP_POS_FRAMES, 1)
            pending = [first_frame]
            def next_clean_frame():
                if pending:
                    frame_now = pending.pop()
                    ok_now = True
                else:
                    ok_now, frame_now = cap.read()
                if not ok_now or frame_now is None:
                    return False, None
                if frame_now.shape[1] != width or frame_now.shape[0] != height:
                    frame_now = cv2.resize(frame_now, (width, height), interpolation=cv2.INTER_AREA)
                frame_now = frame_now[:output_height, :output_width]
                return True, cv2.inpaint(
                    frame_now, mask[:output_height, :output_width], 5, flag
                )

            if platform == "android":
                self._encode_video_android(
                    next_clean_frame, dest, output_width, output_height, fps
                )
                done = 1
            else:
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                out = cv2.VideoWriter(
                    str(dest), fourcc, fps, (output_width, output_height)
                )
                if not out.isOpened():
                    raise RuntimeError("OpenCV could not create the output MP4 on this device.")
                done = 0
                while True:
                    ok_frame, clean_frame = next_clean_frame()
                    if not ok_frame:
                        break
                    out.write(clean_frame)
                    done += 1
                out.release()
                out = None

            # Finalize the MP4 before any Gallery read/copy operation.
            if out is not None:
                out.release()
                out = None
            cap.release()
            cap = None

            if not dest.exists() or dest.stat().st_size <= 0:
                raise RuntimeError("Processed output MP4 is empty.")

            gallery_message = "Saved in app-private exports."
            if platform == "android":
                try:
                    gallery_uri = self._export_video_to_gallery(dest, dest.name)
                    if gallery_uri:
                        gallery_message = "Also exported to Gallery: Movies/FlowCleanAI."
                    else:
                        gallery_message = (
                            "Gallery export unavailable on this Android version; "
                            "saved in app-private exports."
                        )
                except Exception as export_error:
                    gallery_message = (
                        "Gallery export failed; private copy is safe: "
                        + str(export_error)
                    )

            self.set_status(
                f"Video saved (no audio): {dest.name}\n"
                f"{gallery_message}\nPrivate file: {dest}"
            )
        except Exception as e:
            self.set_status(f"Video error: {e}")
        finally:
            if cap is not None:
                cap.release()
            if out is not None:
                out.release()
            self.processing = False


if __name__ == "__main__":
    SmartInpainting().run()
