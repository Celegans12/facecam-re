# Device: Elgato Facecam (our unit)

## Identity (read 2026-12-16, read-only)
- USB **0FD9:0077**, bcdDevice 0x0000, bcdUSB 2.10, device class 0xEF/02/01 (IAD composite), manufacturer string "Elgato", **no serial string**.
- Connected to an Intel USB 3.x host controller.
- Model: **original Facecam (MK.I)**: 0x0077 is its USB 2 PID, normal PID 0x0078 (Elgato device list, see [prior-work.md](prior-work.md)). Firmware version: unknown until it runs on USB 3; see [firmware.md](firmware.md).

## Normal USB 3 mode (read 2026-12-16 after the user moved it to a USB 3 port)
- **0FD9:0078** "Elgato Facecam", bcdUSB 3.00, **bcdDevice 0x0409 = firmware 4.09 (latest)**, iConfiguration "USB-3.0", SuperSpeed, bus 2. Has a serial string (kept only in `dumps/usb3_desc_20261216.txt`, not in git).
- IF 0 UVC VC (interrupt IN 0x82, 64 B); IF 1 UVC VS with alt 1 **isochronous IN 0x83, 1024 B** -> transfer mode currently **iso** (stored in flash); IF 2 HID, interrupt IN 0x89, 1024 B.
- UVC descriptors (read-only, `tools/uvc_desc.py`, 2026-12-16):
  - UVC 1.10, clock 48 MHz. Topology IT 1 (camera) → PU 2 → **XU 3** `{a8e5782b-36e6-4fa1-87f8-83e32b323124}` (9 controls, selectors 8, 18, 19, 20, 21, 25, 26, 27, 28) → OT 4 (USB streaming).
  - CT controls: AE mode, exposure absolute, zoom absolute. PU: brightness, contrast, saturation, sharpness, WB temperature (+auto), power-line frequency. Firmware wires ISO to brightness (protocol.md).
  - VS: UYVY (frame indices 9/4/2!) and MJPEG (1/2/3), each 1920×1080, 1280×720, 960×540 at 60 and 30 fps (interval 166666/333333), default 60 fps. Stills (method 2): UYVY 3840×2160, MJPEG 4128×3096 and 4128×2322: far above the 2 MP IMX462, so stills are upscaled. Colour: BT.709 primaries/transfer, matrix 4 (BT.601).
  - Iso alt 1: EP 0x83 1024 B, SS companion maxburst 15, mult 3, 46,080 B per 125 µs (= 368.6 MB/s ceiling; 1080p60 UYVY needs 249 MB/s). HID report descriptor length 0x22, EP 0x89 interval 81 (hi-speed units).
- **Windows controls quirk:** through DirectShow (`tools/uvcprobe`, GET only) every PU/CT control returns ERROR_NOT_FOUND (0x80070490), even advertised ones; ffmpeg sees all formats. Matches the reported "GET_DEF stalls at enumeration" quirk (Linux loses controls too). Topology nodes: 0/1/3 standard, **node 2 = dev-specific = XU**.
- Streaming check 2026-12-16: ffmpeg 1080p60 UYVY, 180 frames in 3.000 s (exact 60 fps). Frames stay in work/ (room image, never in git).

## USB 2 stub mode (seen first)
The link came up at **high speed (USB 2)**, not SuperSpeed. In that case the camera does not offer its normal webcam; it exposes a placeholder:

| Item | Value |
|---|---|
| Product string (idx 10) | `USB3-REQUIRED-FOR-FACECAM` |
| Configuration string (idx 4) | `USB-2.1` |
| Power | bus powered, 174 mA |
| IF 0 | UVC VideoControl (0E/01), interrupt IN EP 0x82, 64 B |
| IF 1 | UVC VideoStreaming (0E/02), **bulk** IN EP 0x83, 512 B |
| IF 2 | HID (03/00/00), interrupt **OUT only** EP 0x08, 1024 B, bInterval 1 |

- Windows: usbvideo on IF 0 fails with **code 10** (stub UVC tree); HID binds as "HID-compliant vendor-defined device".
- HID report descriptor (read via hidapi): `06 00 ff 09 01 a1 01 19 01 29 01 15 80 25 7f 75 08 96 00 04 81 02 19 02 29 02 15 80 25 7f 75 08 96 00 04 91 02 c0` = usage page 0xFF00 usage 1, collection; **Input 1024 B (usage 1), Output 1024 B (usage 2), no report IDs**. No interrupt IN endpoint, so input is read with GET_REPORT on EP0. Large raw 1 KiB in/out reports = typical bulk-transfer channel (firmware update / vendor protocol). Nothing sent on it.
- **To get the real camera:** plug into a SuperSpeed port with a USB 3 cable (the Facecam's own USB-C to A cable), directly, not through a USB 2 hub. Then re-run `tools/usb_desc.py` and record the full descriptor set here.

## Tools
- `tools/usb_desc.py`: read-only descriptor/string dump of all VID 0x0FD9 devices (`tools/.venv/Scripts/python.exe -I tools/usb_desc.py`).

## XU read sweep (2026-12-16, read-only, `tools/uvcprobe xu …`)
- Windows KS path: XU = topology node 2. **GET_CUR fails with ERROR_BAD_LENGTH (0x80070018) for every selector at every length** (1/2/4/8/41), and selector 16 (hidden version, not advertised) is unknown to the driver (ERROR_NOT_FOUND). Together with the standard-control failures this points at the usbvideo control cache being broken for this camera (GET_DEF stall quirk).
- **BASICSUPPORT works** and gives live ranges that match the CX3 study exactly: sel 8 0-2 (1 B, metering), 18/19/25 0-1 (1 B), 20 1-5000 (4 B, shutter in 50 µs = up to 250 ms), 21 0-100 (2 B, AE speed), 26/27 4 B read-only, 28 0-1 (2 B). Raw output in dumps/.
- Live GET_CUR values need either WinUSB on interface 0 (driver change, needs the user's OK) or a Linux host (uvcvideo `UVCIOC_CTRL_QUERY`).

## Controls while streaming (2026-12-16, read-only, ffmpeg 720p60 running + `uvcprobe`)
- **Every advertised control works on Windows while the camera streams**; idle it stalls them (ERROR_NOT_FOUND / BAD_LENGTH). Confirms the mod study's cause: the CX3 stalls control requests while its ISP-ready flag is 0 (cleared on USB selective suspend, set again after the ISP restarts). Not a Windows driver bug. Fix options: keep the camera awake (disable selective suspend for it) or patch `vc_gate_noncur` / `msos_nosuspend` (wiki/mods.md).
- PU: brightness 128 (0-255, def 128), contrast 5 (0-10, def 3), saturation 32 (0-63, def 35), sharpness 2 (0-4), WB 5000 K auto (2800-12500, step 100). CT: zoom 1 (1-31), exposure -6 auto (-13..-2, log2 s).
- XU GET_CUR live: 8 = 1 (centre-weighted), **20 = 333 × 50 µs = 16.65 ms** (1/60 s), **21 = 32 = the saturation value: the XU 21 GET bug confirmed on the camera**, 25 = 0 (AE unlocked), 26 = 11568 (AE current), 27 = 11796 (AE target, = obtura's constant). Raw in dumps/.

## Still-image test (2026-12-16, user OK; `tools/stilltest`, Windows MediaCapture)
- `PhotoCaptureSource.Photo`: **"The current capture source does not have an independent photo stream" (0xC00DABE6)**. Windows' inbox usbvideo exposes no still pin for this camera (ffmpeg/DirectShow also lists only the "Capture" pin), so the camera's own UVC still path (method 2, trigger, advertised 3840×2160 UYVY / 4128×3096 MJPEG) is **unreachable on Windows** without a different driver.
- `PhotoCaptureSource.Auto`: Windows offers 18 "photo" formats that are just the video formats (UYVY/NV12/MJPG 540p-1080p) and takes photos from the video stream: every capture returned a host-encoded JPEG at the requested video size, **max 1920×1080**, 0.7-1.25 s per photo. Photos in work/capture/stills (room image, never in git).
- So for Windows users the 4K/12 MP stills in the descriptors never happen; the CX3 code would return a 1080p still anyway (size code 0x28, cx3-firmware.md). A direct test needs libusb on interface 1 (driver swap, user OK) — Linux uvcvideo does not implement method-2 stills either.

## Mid-stream PU test (2026-12-16, user OK for safe tests; `tools/pu_midstream.py`)
- Ran with values restored afterwards (contrast 5, saturation 32, sharpness 2 confirmed). **Inconclusive:** the scene was black (frame mean 0.0, max 54: camera covered or room dark), so the metrics were ~0. Repeat with a lit scene.
