"""Shared fast Flow/Gemini mark detection and light-texture repair.
Used by Android and web builds. Only process media you own or are authorised to edit.
"""
from __future__ import annotations
import cv2
import numpy as np


def sample_indices(total_frames: int, limit: int = 12) -> list[int]:
    if total_frames <= 0:
        return list(range(limit))
    count = min(limit, total_frames)
    if count <= 1:
        return [0]
    return np.unique(np.linspace(0, total_frames - 1, count, dtype=np.int32)).tolist()


def detect_persistent_mark(cap, width: int, height: int, total_frames: int,
                           roi=(0.68, 0.66, 1.0, 1.0)) -> np.ndarray:
    """Detect a compact persistent mark from <=12 reduced-resolution samples."""
    result = np.zeros((height, width), dtype=np.uint8)
    scale = min(1.0, 720.0 / max(width, height))
    sw, sh = max(1, round(width * scale)), max(1, round(height * scale))
    rx0, ry0, rx1, ry1 = roi
    x0, y0 = int(sw * rx0), int(sh * ry0)
    x1, y1 = max(x0 + 1, int(sw * rx1)), max(y0 + 1, int(sh * ry1))
    samples = []
    for idx in sample_indices(total_frames):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        if frame.shape[1] != sw or frame.shape[0] != sh:
            frame = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
        samples.append(cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY))
    if len(samples) < min(6, max(1, total_frames)):
        return result
    stack = np.stack(samples).astype(np.float32)
    mean = np.mean(stack, axis=0)
    std = np.std(stack, axis=0)
    median = np.median(stack, axis=0).astype(np.uint8)
    blur = cv2.GaussianBlur(median, (0, 0), 1.2)
    edge = cv2.absdiff(median, blur)
    candidate = ((mean >= 168.0) & (std <= 30.0) &
                 (edge >= 2) & (edge <= 82)).astype(np.uint8) * 255
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, 8)
    rh, rw = candidate.shape
    roi_mask = np.zeros((rh, rw), np.uint8)
    min_area = max(4, int(rw * rh * 0.00002))
    max_area = max(min_area + 1, int(rw * rh * 0.02))
    for k in range(1, n):
        x, y, w, h, area = map(int, stats[k])
        aspect = w / max(1.0, float(h))
        if min_area <= area <= max_area and 2 <= w <= rw * .35 and 2 <= h <= rh * .35 and .18 <= aspect <= 5.5:
            roi_mask[labels == k] = 255
    if not np.any(roi_mask):
        return result
    small = np.zeros((sh, sw), np.uint8)
    small[y0:y1, x0:x1] = roi_mask
    small = cv2.dilate(small, cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (5, 5)), iterations=1)
    return cv2.resize(small, (width, height), interpolation=cv2.INTER_NEAREST)


def inpaint_masked_roi(frame: np.ndarray, mask: np.ndarray,
                       radius: float = 4.0) -> np.ndarray:
    """Fast local inpaint plus a very light edge feather; leave the rest untouched."""
    if frame is None or mask is None or not np.any(mask):
        return frame
    x, y, w, h = cv2.boundingRect((mask > 0).astype(np.uint8))
    pad = max(12, int(max(w, h) * 0.35))
    height, width = frame.shape[:2]
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(width, x + w + pad), min(height, y + h + pad)
    crop = frame[y0:y1, x0:x1]
    crop_mask = mask[y0:y1, x0:x1]
    repaired = cv2.inpaint(crop, crop_mask, radius, cv2.INPAINT_TELEA)
    # Feather only the outer boundary (low strength) to avoid a hard pasted patch.
    alpha = cv2.GaussianBlur(crop_mask, (5, 5), 1.0).astype(np.float32) / 255.0
    alpha = np.clip(alpha, 0.0, 1.0)[..., None]
    blended = np.clip(crop.astype(np.float32) * (1.0 - alpha) +
                      repaired.astype(np.float32) * alpha, 0, 255).astype(np.uint8)
    out = frame.copy()
    out[y0:y1, x0:x1] = blended
    return out
