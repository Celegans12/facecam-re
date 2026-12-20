# Tools

Python tools run from the project root with the venv: `tools\.venv\Scripts\python.exe -I tools\<tool>.py`.
Everything here is **read-only** towards the camera or fully offline.

## Device (read-only)
| Tool | What it does |
|---|---|
| [usb_desc.py](usb_desc.py) | Device/config descriptors and strings of every `0FD9` device (libusb cache) |
| [uvc_desc.py](uvc_desc.py) | Decodes UVC class descriptors: units, XU GUID/selectors, formats, frames, stills, endpoints |
| [uvcprobe/](uvcprobe/) | C# (.NET 8) DirectShow probe: standard PU/CT controls, topology nodes, XU GET_LEN/GET_CUR. No set path exists in the code. `dotnet build -c Release`, then `uvcprobe std` / `nodes` / `xu 8,18` |

## Firmware (offline)
| Tool | What it does |
|---|---|
| [fw_parse.py](fw_parse.py) | Splits `FW_Facecam_Base_*.bin`: Elgato header, CX3 "CY" sections (checksum check), ISP blob; `--extract` |
| [fw_patch.py](fw_patch.py) | Patch builder: JSON spec {addr/file/flash, old, new} -> verified patched update file in work/patched/ (CY checksum recomputed, header kept); `--selftest`. Specs: [patches/](patches/). Never flashes |
| [cx3_strrefs.py](cx3_strrefs.py) | CX3 strings → functions whose literal pools point at them |
| Others (`cx3_*`, `isp_*`, `fw_sigcheck.py`) | Added by the code studies; see [re/reports/](../re/reports/) |

## Ghidra ([re/ghidra/](../re/ghidra/))
| Script | Use |
|---|---|
| Cx3Setup.java | Pre-script: I-TCM block, entry point, ARM aggressive finder |
| FindArmPrologues.java | Creates functions at unclaimed ARM `push {…, lr}` prologues |
| DecompileAll.java | Writes `<program>.c` + function index TSV |

