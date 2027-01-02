# FlowCleanAI — Professional Product Specification

## Product promise
A mobile-first, offline-first Android editor for cleaning media the user owns or is authorized to edit. Never claim perfect AI restoration: show a preview and disclose when a method is approximate.

## Feature set

### 1. Import and project handling
- Android system Photo Picker / Storage Access Framework for images and videos.
- MP4, MOV, MKV, WebM and 3GP support only when the installed decoder can read them; show a clear unsupported-codec error.
- File metadata: duration, dimensions, frame rate, file size, audio-track presence.
- Recent projects, resumable edit settings, safe temporary-file cleanup.
- Multi-select import and batch queue with per-item progress, retry and partial-success reporting.

### 2. Image cleanup
- Freehand brush, rectangle and polygon selection; add multiple regions.
- Undo/redo, clear, feather/expand mask, zoom and pan.
- Repair modes: OpenCV Telea, Navier–Stokes, blur, pixelate/mosaic, solid colour and edge/smooth fill.
- Before/after preview, compare slider, original-preserving export.
- PNG/JPEG export with selectable quality; preserve EXIF orientation where possible.

### 3. Video cleanup
- Video preview and scrub timeline with frame stepping.
- Multiple independent selection regions.
- Per-region start/end time range; enable/disable a region.
- Static mark detection using temporal consensus; user confirms/edit detected regions.
- Manual keyframes and motion-follow/tracking are a later phase; do not pretend fixed masks track moving marks.
- Removal modes: inpaint, blur, mosaic, colour fill, matte/patch fill and crop-out.
- Preview a short range before full export.
- Preserve source resolution and frame rate by default where supported; user-selectable 480p/720p/1080p and bitrate presets.
- Preserve original audio by stream-copy muxing when codec/container support allows; if mux fails, keep a silent intermediate only as a clearly disclosed fallback and never silently discard audio.
- Export to Gallery via MediaStore and app-private export folder; share sheet.

### 4. Creator utilities
- Crop presets: Original, 9:16, 16:9, 1:1, 4:5; rotate 90/180/270.
- Video trim with start/end time.
- Compress with size estimate and before/after comparison.
- Extract audio to supported formats only if the Android encoder is available.
- Add user-owned text/image watermark (position, scale, opacity, duration).
- Batch export queue with cancel/retry and progress.
- Hindi and English UI; voice shortcuts for import, detect, clean, preview, save.

### 5. Reliability, privacy and accessibility
- Offline processing by default; no media upload.
- Explain that detection is heuristic unless a real ML model is bundled.
- File-size, duration, resolution and low-memory guards.
- Never overwrite source files; create a new output.
- Detect missing audio and report it.
- Handle rotation metadata, variable frame rate and odd dimensions.
- Clear error messages, crash-safe temp cleanup, progress and cancellation.
- Touch targets, dark/light contrast, screen-reader labels, Hindi/English strings.
- Permission minimization and privacy policy.

## Delivery phases
1. Stabilize current Android build and codec compatibility; correct misleading UI labels.
2. Reliable video export with original-audio muxing and metadata validation.
3. Manual multi-region video masks with per-region time ranges and preview.
4. Image modes, undo/redo, crop/rotate and robust export.
5. Batch queue, compression, trim, custom watermark and history.
6. Motion tracking / ML inpainting only after model size, licensing, device performance and accuracy are validated.

## Acceptance tests (must pass before calling a release stable)
- Image: PNG/JPEG import, mask, undo, clear, repair, save, reopen.
- Video: H.264/AAC MP4 import; mark remains stationary; output plays; audio present and in sync.
- No-audio source: output succeeds and UI says source had no audio.
- Unsupported codec: clear actionable error, no crash.
- 9:16 and landscape videos; odd dimensions; rotation metadata.
- Long/large file: memory guard and progress; cancel does not corrupt source.
- Gallery export and app-private fallback.
- Batch partial failure does not lose successful outputs.
- Compare original and result; verify source file is unchanged.

## Product truth
The current implementation is a prototype. The current video detector focuses on a lower-right persistent mark and the Android video encoder currently writes silent video. Features above are targets, not claims that they are already implemented. A release is stable only after device-level acceptance tests pass.
