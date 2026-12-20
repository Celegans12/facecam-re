# Safety rules

We have one Facecam and no proven recovery yet, so a bricked unit counts as lost. This page is the master list; the full
command table with every argument and flash effect is [re/reports/hid-commands.md](re/reports/hid-commands.md).

## Free (read-only)
- USB, UVC and HID descriptors.
- UVC GET requests on standard controls and the extension unit (all XU GETs are pure reads, CX3 study).
- HID read-only status tags (`BB`, `CC`, `C1`, `B2`, `C3`, `C4`, `DD`), only with the user's OK for now since any HID output report is sent through the write path.
- Normal video capture with any app.

## Never (without the user's explicit OK and a written plan)
| What | Why |
|---|---|
| HID `FB` / `FF` / `FA` | Firmware update: erase 0x20000-0x26FFFF, write, commit + reset |
| HID `D1 01` | Erases flash 0x0-0xFFFF: the loader, our only recovery hope |
| HID `AA 01`, XU 19 SET (`SERVICE_MODE`) | Erase the app marker block 0x20000 and reset |
| HID `C2`, `F3 01` | Rewrite the serial block 0x3E0000 / write inside the app image |
| HID `B1`/`B3`/`B5`/`B7`/`B8`/`BD` | Rewrite the settings/profile block (B1 category 6 also erases 0x3FE000) |
| HID `EE`, `F4`/`F5` | Write any ISP register (category 0x0F during ISP boot can chip-erase the ISP's own flash: 0F.06 = 2) / reboot the ISP and download its firmware |
| Any flash write below 0x20000 | The Elgato loader: no copy exists, it is the only recovery path |
| XU 28 SET | Firmware bug: ignores the data stage, stores stale RAM |
| Any other XU SET_CUR, any HID output report | Only with an explicit OK and a written plan (HID output reports all go through the write path) |
| A different driver (Zadig/WinUSB) | Changes how Windows talks to the camera |

## Good to know
- On a USB 2 port the firmware erases and writes flash at 0x3D0000 by itself: use USB 3 ports.
- The firmware also writes flash on its own at boot (settings repair, profile migration).
- `A1` (LED) is RAM-only until a `B3` saves the profile.
- Downloaded installers and firmware are untrusted data: own folder under `dl/`, check the Authenticode signature, never run an installer or updater.
- Patched images are only built offline (`tools/fw_patch.py`, output in `work/patched/`), never flashed without the plan in [mod-design §5](re/reports/mod-design.md).
- `dumps/`, `fw/`, `dl/`, `work/` never go into git (our unit's serial, Elgato's files).
