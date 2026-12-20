# Latency

- No published ms figures for the Facecam (reviews say only "best in class"); 2026-12-16 search.
- Facts: uncompressed UYVY 1080p60 over USB 3 bulk (no encoder in the path); exposure > 1/60 drops 60 fps; "30 fps" setting = variable 15-30 fps.
- Plan: measure glass-to-glass with the flash method at 1080p60 UYVY, 720p60, MJPEG, bulk vs iso.

## Measurement tool (2026-12-16)
- `tools/latency_flash.py LABEL [flashes] [UYVY|MJPG] [w] [h] [fps]`: flash method: the result includes the PC monitor's and Windows' own delay, equal for every mode, so differences between modes are the camera's. Full-screen black/white flashes on the primary monitor; the Facecam must point at the monitor. Finds the Facecam automatically (OpenCV DirectShow index 1 here; index 0 is a 1024×576 virtual camera). Results to dumps/.
- Plan: UYVY 1080p60, UYVY 720p60, MJPG 1080p60, MJPG 720p60, 30 fps variants; then bulk vs iso (needs a flash write via HID B7: user OK).
- CX3 side adds < 1 ms (4 DMA buffers of 37-55 KB, no frame store, CX3 study).
- **ISP (Round 2, 2026-12-16, static): frame-store based, not line-streaming.** Sensor RAW → DRAM (2 buffers, swapped at input-frame-done) → memory-to-memory processing pass → YCC in DRAM (2 buffers) → MIPI output block 0x600E0000 DMA-reads the finished frame (MJPEG: + JPEG encode stage). Output of frame N starts only after its full readout (8.1 ms, every mode) and its processing pass. Estimate (I, not measured): readout start → frame N complete at the CX3 ≈ **20-30 ms UYVY 60 fps, 17-33 ms MJPEG 60 fps, 15-24 ms UYVY 120 fps, 25-60 ms at 30 fps** (≈ 1-2 frame periods + readout). Mode-table field n is the MIPI lane count, not a buffer count. Lowest-latency candidate: UYVY 540p/720p at 120 fps (ISP picks the 120 fps sensor list for codes 0x69/0x66, CX3 entries exist, mods.md). Detail: re/reports/isp-firmware.md §R2.1, §R2.5.

## Delivered frame rate per mode (2026-12-16, measured, dark scene, `tools/mode_fps.py`)
| Mode | Delivered | Interval median / p95 / max | First frame after open |
|---|---|---|---|
| UYVY 1080p60 | 59.50 fps | 16.0 / 31.4 / 32.4 ms (some frames dropped) | 154 ms |
| UYVY 720p60, 540p60 | 59.99 fps | 16.0 / 17.3 / 32.2 ms | 150 ms |
| MJPG 1080p60 / 720p60 / 540p60 | 59.74 / 59.99 / 59.98 fps | 16.0 / 16.4-18.8 / ~33 ms | 150-154 ms |
| **every "30 fps" mode (UYVY and MJPG)** | **≈ 15 fps** (17.1 for UYVY 1080p) | 64 / 80 / 80 ms | 74-137 ms |
- **Correction (live beats static):** isp-firmware Round 3 inferred that the CX3's 03.0A = 4 caps exposure at 1/60 s even at 30 fps. Measured: in low light the 30 fps modes fall to 15 fps (long exposure, variable frame rate, as Elgato's help article describes), while 60 fps modes hold 60. So the 1/60 cap only applies to the 60 fps modes; the CX3 must select a different AE program line for 30 fps (to verify in the code).
- For latency: **always use a 60 fps mode**; a 30 fps mode in dim light adds up to 64 ms per frame. UYVY 1080p60 shows occasional 2-frame gaps (p95 31 ms) at 249 MB/s; 720p60 does not.
- Stream start: first frame 150 ms after open for 60 fps modes (ISP fixed waits ≥ 200 ms are partly overlapped with Windows graph setup).
