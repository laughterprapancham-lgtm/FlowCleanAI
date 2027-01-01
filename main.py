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
BoxLayout:
    orientation: "vertical"
    padding: "8dp"
    spacing: "5dp"
    canvas.before:
        Color:
            rgba: (.05, .06, .1, 1)
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: "FLOWCLEAN AI — IMAGE & VIDEO"
        size_hint_y: None
        height: "36dp"
        color: (.7, .6, 1, 1)
        bold: True
    BoxLayout:
        size_hint_y: None
        height: "44dp"
        spacing: "5dp"
        Button:
            text: "CHOOSE IMAGE"
            on_release: app.pick()
        Button:
            text: "CHOOSE VIDEO"
            background_color: (.2, .55, .9, 1)
            on_release: app.pick_video()
    PaintArea:
        id: paint
        size_hint_y: 1
    VideoPreview:
        id: video_preview
        size_hint_y: None
        height: "74dp"
    BoxLayout:
        size_hint_y: None
        height: "42dp"
        spacing: "5dp"
        Button:
            text: "AUTO SCAN IMAGE"
            on_release: app.scan_image()
        Button:
            text: "AUTO SCAN VIDEO"
            on_release: app.preview_video_mark()
    BoxLayout:
        size_hint_y: None
        height: "42dp"
        Button:
            text: "SAY REMOVE"
            on_release: app.listen_remove_command()
    BoxLayout:
        size_hint_y: None
        height: "46dp"
        spacing: "5dp"
        Button:
            text: "AUTO CLEAN IMAGE"
            on_release: app.auto_clean_image()
        Button:
            text: "AUTO CLEAN VIDEO"
            background_color: (.2, .75, .45, 1)
            on_release: app.start_auto_video()
    Button:
        text: "SAVE REPAIRED PNG"
        size_hint_y: None
        height: "44dp"
        on_release: app.save()
    Label:
        text: app.status
        size_hint_y: None
        height: "46dp"
        color: (.7, .95, .75, 1)
        text_size: self.width, None
        halign: "center"
        valign: "middle"
"""


class PaintArea(Widget):
    def on_touch_down(self, t):
        if self.collide_point(*t.pos) and self.app and self.app.image is not None:
            t.grab(self)
            self.app.start(self.map(t.pos))
            return True
        return super().on_touch_down(t)

    def on_touch_move(self, t):
        if t.grab_current is self:
            self.app.move(self.map(t.pos))
            return True
        return super().on_touch_move(t)

    def on_touch_up(self, t):
        if t.grab_current is self:
            t.ungrab(self)
            self.app.finish()
            return True
        return super().on_touch_up(t)

    def map(self, pos):
        w, h = self.app.image.size
        scale = min(self.width / w, self.height / h)
        dw, dh = w * scale, h * scale
        left = self.x + (self.width - dw) / 2
        bottom = self.y + (self.height - dh) / 2
        image_x = (pos[0] - left) / scale
        image_y = h - ((pos[1] - bottom) / scale)
        return (
            max(0, min(w - 1, int(image_x))),
            max(0, min(h - 1, int(image_y))),
        )

    def mark(self, pts, size):
        if not pts or self.app.image is None:
            return
        image_w, image_h = self.app.image.size
        scale = min(self.width / image_w, self.height / image_h)
        draw_w, draw_h = image_w * scale, image_h * scale
        left = self.x + (self.width - draw_w) / 2
        bottom = self.y + (self.height - draw_h) / 2
        screen_points = [(left + x * scale, bottom + (image_h - y) * scale) for x, y in pts]
        screen_size = max(2, float(size) * scale)
        with self.canvas:
            Color(1, .2, .2, .75)
            if len(screen_points) == 1:
                x, y = screen_points[0]
                Ellipse(pos=(x - screen_size / 2, y - screen_size / 2),
                        size=(screen_size, screen_size))
            else:
                Line(points=[v for p in screen_points for v in p],
                     width=max(1, screen_size), cap="round", joint="round")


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

    def finish(self):
        if self.current:
            self.strokes.append((self.current[:], int(self.brush)))
        self.current = []

    def redraw_mask(self):
        self.mask[:] = 0
        self.root.ids.paint.canvas.clear()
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
            self.status = "Mask cleared."

    def show(self, im):
        buf = BytesIO()
        im.save(buf, format="PNG")
        buf.seek(0)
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

    def scan_image(self):
        if self.image is None:
            self.status = "Choose an image first."
            return
        try:
            rgb = np.asarray(self.image)
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            local = cv2.GaussianBlur(gray, (5, 5), 0)
            bright = cv2.inRange(local, 165, 255)
            texture = cv2.absdiff(gray, local)
            candidate = cv2.bitwise_and(bright, cv2.inRange(texture, 0, 24))
            h, w = gray.shape[:2]
            corner = np.zeros((h, w), np.uint8)
            bh, bw = max(1, int(h * .30)), max(1, int(w * .30))
            corner[:bh, :bw] = 255
            corner[:bh, w-bw:] = 255
            corner[h-bh:, :bw] = 255
            corner[h-bh:, w-bw:] = 255
            candidate = cv2.bitwise_and(candidate, corner)
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 5))
            candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE, kernel, iterations=2)
            candidate = cv2.dilate(candidate, np.ones((3, 3), np.uint8), iterations=1)
            count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, 8)
            mask = np.zeros((h, w), np.uint8)
            boxes = []
            min_area = max(12, int(w * h * 0.00002))
            max_area = int(w * h * 0.04)
            for i in range(1, count):
                x, y, bw2, bh2, area = [int(v) for v in stats[i]]
                if min_area <= area <= max_area and bw2 >= 3 and bh2 >= 3:
                    mask[labels == i] = 255
                    boxes.append((x, y, bw2, bh2))
            if not boxes:
                self.image_scanned = False
                self.status = "No clear watermark candidate found. Choose another image or check manually."
                self.root.ids.video_preview.set_preview(self.image, [])
                return
            self.mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)), iterations=1)
            self.image_boxes = boxes
            self.image_scanned = True
            self.root.ids.video_preview.set_preview(self.image, boxes)
            self.status = f"Scan complete: {len(boxes)} candidate mark area(s). Red boxes show detected areas. Tap REMOVE IMAGE MARKS."
        except Exception as e:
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
        Detect a persistent bright logo/watermark anywhere in the frame.
        Corner regions are checked with a slightly more sensitive threshold,
        then small stable connected components across the full frame are kept.
        """
        sample_count = min(24, max(1, total_frames if total_frames > 0 else 12))
        if total_frames > 0:
            indices = np.linspace(0, max(0, total_frames - 1),
                                  sample_count, dtype=int)
        else:
            indices = np.arange(sample_count, dtype=int)

        samples = []
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height),
                                   interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            samples.append(gray.astype(np.float32))

        if len(samples) < 2:
            return np.zeros((height, width), np.uint8)

        stack = np.stack(samples, axis=0)
        mean_val = np.mean(stack, axis=0)
        std_val = np.std(stack, axis=0)

        # Stable bright pixels anywhere in the image. The lower variance
        # requirement rejects moving highlights and most scene content.
        stable = (mean_val >= 178) & (std_val <= 20)
        # A little extra sensitivity in the four corner zones, where
        # channel logos/watermarks are commonly placed.
        corner = np.zeros((height, width), dtype=bool)
        y_band = max(1, int(height * 0.28))
        x_band = max(1, int(width * 0.28))
        corner[:y_band, :x_band] = True
        corner[:y_band, width-x_band:] = True
        corner[height-y_band:, :x_band] = True
        corner[height-y_band:, width-x_band:] = True
        stable |= corner & (mean_val >= 155) & (std_val <= 28)

        raw = stable.astype(np.uint8) * 255
        # Group nearby glyphs into complete multi-part watermark regions.
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 7))
        raw = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, kernel, iterations=2)

        count, labels, stats, _ = cv2.connectedComponentsWithStats(
            raw, connectivity=8
        )
        full_mask = np.zeros((height, width), np.uint8)
        frame_area = float(width * height)
        min_area = max(8, int(frame_area * 0.000015))
        max_area = int(frame_area * 0.025)

        for label in range(1, count):
            x, y, w, h, area = [int(v) for v in stats[label]]
            if area < min_area or area > max_area:
                continue
            if w < 2 or h < 2:
                continue
            # Exclude long static borders/subtitles; watermark components are
            # normally compact. Permit moderately wide wordmarks.
            aspect = float(w) / max(1.0, float(h))
            if aspect > 12.0 or aspect < 0.08:
                continue
            component = (labels[y:y+h, x:x+w] == label).astype(np.uint8) * 255
            full_mask[y:y+h, x:x+w] = cv2.bitwise_or(
                full_mask[y:y+h, x:x+w], component
            )

        if not np.any(full_mask):
            return full_mask

        # Expand slightly to cover anti-aliased edges around the detected mark.
        expand = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        full_mask = cv2.dilate(full_mask, expand, iterations=2)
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
        from jnius import autoclass, jarray
        MediaCodec = autoclass("android.media.MediaCodec")
        MediaFormat = autoclass("android.media.MediaFormat")
        MediaMuxer = autoclass("android.media.MediaMuxer")
        BufferInfo = autoclass("android.media.MediaCodec$BufferInfo")
        CodecInfo = autoclass("android.media.MediaCodecInfo")
        mime = "video/avc"
        fmt = MediaFormat.createVideoFormat(mime, int(width), int(height))
        fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                       CodecInfo.CodecCapabilities.COLOR_FormatYUV420Planar)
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
                    ok, frame = next_frame()
                    input_index = codec.dequeueInputBuffer(10000)
                    if input_index >= 0:
                        input_buffer = codec.getInputBuffer(input_index)
                        input_buffer.clear()
                        if ok and frame is not None:
                            yuv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
                            raw = yuv.tobytes()
                            signed = [v if v < 128 else v - 256 for v in raw]
                            input_buffer.put(jarray('b', signed))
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
                self.set_status("No bright corner mark detected. Try another video.")
                return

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
