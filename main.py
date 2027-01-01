from pathlib import Path
from PIL import Image
from kivy.app import App
from kivy.lang import Builder
from kivy.properties import StringProperty, NumericProperty
from kivy.utils import platform
from kivy.clock import Clock
from plyer import filechooser

KV = r"""
BoxLayout:
    orientation: "vertical"
    padding: "16dp"
    spacing: "10dp"
    canvas.before:
        Color:
            rgba: (0.055, 0.065, 0.10, 1)
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: "IMAGE CROPPER"
        color: (0.68, 0.58, 1, 1)
        bold: True
        font_size: "24sp"
        size_hint_y: None
        height: "42dp"
    Label:
        text: "Select an image • Adjust crop • Save a new copy"
        color: (0.78, 0.80, 0.88, 1)
        size_hint_y: None
        height: "28dp"
    Button:
        text: "CHOOSE IMAGE"
        size_hint_y: None
        height: "48dp"
        on_release: app.pick_image()
    Image:
        id: preview
        source: ""
        fit_mode: "contain"
        allow_stretch: True
    Label:
        text: "Crop width: " + str(int(app.crop_width)) + "%"
        size_hint_y: None
        height: "24dp"
        color: "white"
    Slider:
        min: 10
        max: 100
        value: 90
        on_value: app.crop_width = self.value
    Label:
        text: "Crop height: " + str(int(app.crop_height)) + "%"
        size_hint_y: None
        height: "24dp"
        color: "white"
    Slider:
        min: 10
        max: 100
        value: 90
        on_value: app.crop_height = self.value
    Label:
        text: "Crop is centered. Original image remains unchanged."
        color: (0.70, 0.72, 0.80, 1)
        size_hint_y: None
        height: "26dp"
    Button:
        text: "CROP & SAVE NEW IMAGE"
        size_hint_y: None
        height: "52dp"
        background_color: (0.42, 0.30, 0.92, 1)
        on_release: app.crop_and_save()
    Label:
        text: app.status
        color: (0.70, 0.92, 0.76, 1)
        size_hint_y: None
        height: "46dp"
        text_size: self.width, None
"""

class ImageCropper(App):
    status = StringProperty("Choose an image to begin.")
    crop_width = NumericProperty(90)
    crop_height = NumericProperty(90)
    source_path = StringProperty("")

    def build(self):
        self.title = "Image Cropper"
        return Builder.load_string(KV)

    def pick_image(self):
        try:
            filechooser.open_file(on_selection=self._selected,
                                  filters=[("Images", "*.png", "*.jpg", "*.jpeg", "*.webp")])
        except Exception as exc:
            self.status = f"Picker error: {exc}"

    def _selected(self, selection):
        if not selection:
            return
        self.source_path = selection[0]
        self.root.ids.preview.source = self.source_path
        self.root.ids.preview.reload()
        self.status = f"Selected: {Path(self.source_path).name}"

    def crop_and_save(self):
        if not self.source_path:
            self.status = "Choose an image first."
            return
        try:
            with Image.open(self.source_path) as original:
                image = original.convert("RGBA") if original.mode in ("P", "LA") else original.copy()
                w, h = image.size
                cw = max(1, int(w * self.crop_width / 100))
                ch = max(1, int(h * self.crop_height / 100))
                left = (w - cw) // 2
                top = (h - ch) // 2
                result = image.crop((left, top, left + cw, top + ch))
                src = Path(self.source_path)
                out_dir = Path(App.get_running_app().user_data_dir) / "exports"
                if platform == "android":
                    out_dir = Path("/storage/emulated/0/Pictures/ImageCropper")
                out_dir.mkdir(parents=True, exist_ok=True)
                output = out_dir / f"{src.stem}_cropped.png"
                result.save(output, format="PNG")
            self.status = f"Saved: {output}"
        except Exception as exc:
            self.status = f"Could not save: {exc}"

if __name__ == "__main__":
    ImageCropper().run()
