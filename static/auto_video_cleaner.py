import cv2
import numpy as np
import subprocess
import os

def auto_detect_corner_mask(cap, num_samples=15, corner_ratio_w=0.22, corner_ratio_h=0.14):
    """
    वीडियो के कई फ्रेम को चेक करके नीचे दाईं ओर (Bottom-Right)
    लगातार दिखने वाले चमकदार मार्क/आइकन का ऑटोमैटिक मास्क बनाता है।
    """
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    x_start = int(width * (1 - corner_ratio_w))
    y_start = int(height * (1 - corner_ratio_h))

    step = max(1, total_frames // num_samples)
    rois = []

    for i in range(0, total_frames, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ret, frame = cap.read()
        if not ret:
            break
        roi = frame[y_start:height, x_start:width]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        rois.append(gray.astype(np.float32))
        if len(rois) >= num_samples:
            break

    if not rois:
        return np.zeros((height, width), dtype=np.uint8)

    # जो हिस्सा सभी फ्रेम्स में एक जैसा (static) और थोड़ा चमकदार हो, उसकी पहचान
    median_roi = np.median(rois, axis=0)
    std_roi = np.std(rois, axis=0)

    # हाई ब्राइटनेस + कम बदलाव = स्टैटिक वॉटरमार्क/आइकन
    brightness_thresh = np.percentile(median_roi, 88)
    mask_roi = ((median_roi > brightness_thresh) & (std_roi < 25)).astype(np.uint8) * 255

    # मास्क को थोड़ा फैलाना (dilate) ताकि किनारे साफ ब्लेंड हों
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask_roi = cv2.dilate(mask_roi, kernel, iterations=2)

    # पूरा फ्रेम मास्क तैयार करें
    full_mask = np.zeros((height, width), dtype=np.uint8)
    full_mask[y_start:height, x_start:width] = mask_roi
    return full_mask


def clean_video_auto(input_video, output_video):
    cap = cv2.VideoCapture(input_video)
    if not cap.isOpened():
        raise ValueError("वीडियो फाइल नहीं खुल सकी!")

    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    print("1/3: कोने का मार्क ऑटो-डिटेक्ट किया जा रहा है...")
    mask = auto_detect_corner_mask(cap)

    temp_video = output_video + ".temp.mp4"
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(temp_video, fourcc, fps, (width, height))

    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    print("2/3: हर फ्रेम पर Smart Inpainting चल रही है...")
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        # बिना कुछ क्रॉप किए आसपास के बैकग्राउंड रंग से भरना
        cleaned_frame = cv2.inpaint(frame, mask, inpaintRadius=4, flags=cv2.INPAINT_TELEA)
        out.write(cleaned_frame)

    cap.release()
    out.release()

    print("3/3: ओरिजिनल ऑडियो को वापस जोड़ा जा रहा है (FFmpeg)...")
    # FFmpeg से ओरिजिनल ऑडियो को बिना क्वालिटी लॉस के वापस मर्ज करना
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-i", temp_video,
        "-i", input_video,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-map", "0:v:0", "-map", "1:a:0?",
        "-c:a", "copy",
        "-shortest",
        output_video
    ]
    subprocess.run(ffmpeg_cmd, check=True)

    if os.path.exists(temp_video):
        os.remove(temp_video)

    print(f"सफल! क्लीन वीडियो यहाँ सेव हुआ: {output_video}")


if __name__ == "__main__":
    inp = input("वीडियो का पाथ डालें (जैसे /sdcard/Download/video.mp4): ").strip()
    if os.path.exists(inp):
        base, ext = os.path.splitext(inp)
        out_path = f"{base}_clean.mp4"
        clean_video_auto(inp, out_path)
    else:
        print("फाइल नहीं मिली!")
