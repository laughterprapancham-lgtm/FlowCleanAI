"""Fast automatic Flow/Gemini sparkle cleanup using the shared Android/web engine."""
import os
import subprocess
import cv2
import imageio_ffmpeg
from fast_video import detect_persistent_mark, inpaint_masked_roi


def clean_video_auto(input_video, output_video, progress_callback=None):
    cv2.setNumThreads(1)
    cap = cv2.VideoCapture(input_video)
    if not cap.isOpened():
        raise ValueError("Video could not be opened. Try a standard H.264 MP4.")
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not fps or fps <= 0 or width < 2 or height < 2 or count < 1:
        cap.release()
        raise ValueError("Unsupported or incomplete video metadata.")
    if count / fps > 120:
        cap.release()
        raise ValueError("Video exceeds the 120-second limit.")

    if progress_callback:
        progress_callback(5, "Fast reference scan (up to 12 frames)…")
    mask = detect_persistent_mark(cap, width, height, count)
    if not mask.any():
        cap.release()
        raise ValueError("Could not confidently match the Flow/Gemini sparkle in the expected corner. No output was created.")

    temp = output_video + ".silent.mp4"
    writer = cv2.VideoWriter(temp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise RuntimeError("Could not initialise video encoder.")

    processed = 0
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            writer.write(inpaint_masked_roi(frame, mask, 4.0))
            processed += 1
            if progress_callback and (processed % max(1, count // 40) == 0 or processed == count):
                progress_callback(8 + int(78 * processed / max(1, count)),
                                  f"Shared fast cleanup: {processed}/{count} frames")
    finally:
        cap.release()
        writer.release()

    if processed < 1 or not os.path.exists(temp) or os.path.getsize(temp) < 1000:
        raise RuntimeError("No video frames were exported.")
    if progress_callback:
        progress_callback(90, "Finalising MP4 and retaining original audio…")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ffmpeg, "-y", "-i", temp, "-i", input_video,
           "-map", "0:v:0", "-map", "1:a:0?",
           "-c:v", "libx264", "-preset", "ultrafast", "-tune", "fastdecode",
           "-crf", "19", "-pix_fmt", "yuv420p", "-threads", "1",
           "-c:a", "copy", "-shortest", "-movflags", "+faststart", output_video]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass
    if result.returncode or not os.path.exists(output_video) or os.path.getsize(output_video) < 1000:
        raise RuntimeError("MP4 export failed: " + (result.stderr or "unknown FFmpeg error")[-900:])
    if progress_callback:
        progress_callback(100, "Export ready.")
    return output_video
