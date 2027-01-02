import cv2
import numpy as np
import subprocess
import os

def auto_detect_corner_mask(cap, num_samples=10, corner_ratio_w=0.32, corner_ratio_h=0.22):
    """Fast temporal consensus over <=10 downscaled frames in lower-right ROI."""
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if width < 2 or height < 2:
        return np.zeros((max(1, height), max(1, width)), dtype=np.uint8)

    scale = min(1.0, 720.0 / max(width, height))
    sw, sh = max(1, int(width * scale)), max(1, int(height * scale))
    x_start, y_start = int(sw * (1 - corner_ratio_w)), int(sh * (1 - corner_ratio_h))
    count = min(num_samples, total_frames) if total_frames > 0 else num_samples
    indices = np.unique(np.linspace(0, max(0, total_frames - 1), max(1, count), dtype=int)) if total_frames > 0 else range(count)
    samples = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ret, frame = cap.read()
        if not ret or frame is None:
            continue
        small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA) if frame.shape[1] != sw or frame.shape[0] != sh else frame
        samples.append(cv2.cvtColor(small[y_start:sh, x_start:sw], cv2.COLOR_BGR2GRAY))
    if len(samples) < 4:
        return np.zeros((height, width), dtype=np.uint8)

    stack = np.stack(samples).astype(np.float32)
    median = np.median(stack, axis=0).astype(np.uint8)
    mean = np.mean(stack, axis=0)
    std = np.std(stack, axis=0)
    blur = cv2.GaussianBlur(median, (0, 0), 1.2)
    edges = cv2.absdiff(median, blur)
    candidate = ((mean >= 168) & (std <= 30) & (edges >= 2) & (edges <= 82)).astype(np.uint8) * 255
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, 8)
    rh, rw = candidate.shape
    roi_mask = np.zeros((rh, rw), dtype=np.uint8)
    min_area, max_area = max(4, int(rw * rh * 0.00002)), max(5, int(rw * rh * 0.02))
    for k in range(1, n):
        x, y, w, h, area = map(int, stats[k])
        aspect = w / max(1.0, float(h))
        if min_area <= area <= max_area and 2 <= w <= rw * .35 and 2 <= h <= rh * .35 and .18 <= aspect <= 5.5:
            roi_mask[labels == k] = 255
    if not np.any(roi_mask):
        return np.zeros((height, width), dtype=np.uint8)
    small_mask = np.zeros((sh, sw), dtype=np.uint8)
    small_mask[y_start:sh, x_start:sw] = cv2.dilate(roi_mask, np.ones((5, 5), np.uint8), iterations=1)
    return cv2.resize(small_mask, (width, height), interpolation=cv2.INTER_NEAREST)


def clean_video_auto(input_video, output_video):
    cap = cv2.VideoCapture(input_video)
    if not cap.isOpened():
        raise ValueError("वीडियो फाइल नहीं खुल सकी!")

    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    mask = auto_detect_corner_mask(cap)

    temp_video = output_video + ".temp.mp4"
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(temp_video, fourcc, fps, (width, height))

    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if np.any(mask):
            x, y, w, h = cv2.boundingRect((mask > 0).astype(np.uint8))
            pad = max(12, int(max(w, h) * 0.35))
            x0, y0 = max(0, x-pad), max(0, y-pad)
            x1, y1 = min(width, x+w+pad), min(height, y+h+pad)
            cleaned_frame = frame.copy()
            cleaned_frame[y0:y1, x0:x1] = cv2.inpaint(
                frame[y0:y1, x0:x1], mask[y0:y1, x0:x1],
                inpaintRadius=4, flags=cv2.INPAINT_TELEA)
        else:
            cleaned_frame = frame
        out.write(cleaned_frame)

    cap.release()
    out.release()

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

    return output_video
