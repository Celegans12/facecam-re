# Glass-to-glass latency, flash method. A full-screen window on the PC monitor switches black -> white at known
# times; the Facecam, pointed at that monitor, is captured and the brightness change is timestamped.
# Result = monitor output delay + camera (sensor, ISP, CX3, USB) + Windows/DirectShow/OpenCV. Equal PC-side cost for
# every mode, so differences between modes are the camera's.
#   tools/.venv/Scripts/python.exe -I tools/latency_flash.py LABEL [flashes] [format UYVY|MJPG] [width] [height] [fps] [cam index]
# Saves to dumps/latency-<label>-<time>.txt. Read-only towards the camera (normal video capture only).
import ctypes, os, random, statistics, sys, threading, time
import tkinter as tk
import cv2

label = sys.argv[1] if len(sys.argv) > 1 else "test"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 30
FMT = sys.argv[3] if len(sys.argv) > 3 else "UYVY"
W = int(sys.argv[4]) if len(sys.argv) > 4 else 1920
H = int(sys.argv[5]) if len(sys.argv) > 5 else 1080
FPS = int(sys.argv[6]) if len(sys.argv) > 6 else 60
CAM = int(sys.argv[7]) if len(sys.argv) > 7 else -1
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def open_cam(idx):
    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*FMT))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, W); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H); cap.set(cv2.CAP_PROP_FPS, FPS)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


if CAM < 0:   # find the Facecam: the device that accepts 1920x1080 UYVY (other webcams here do not)
    for i in range(6):
        c = open_cam(i)
        if c.isOpened() and int(c.get(cv2.CAP_PROP_FRAME_WIDTH)) == W:
            ok, _ = c.read()
            if ok:
                CAM = i; cap = c; break
        c.release()
    else:
        sys.exit("Facecam not found; pass the camera index")
else:
    cap = open_cam(CAM)
fourcc = (int(cap.get(cv2.CAP_PROP_FOURCC)) & 0xFFFFFFFF).to_bytes(4, "little").decode(errors="replace")
print(f"camera {CAM}: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))} {fourcc} req {FPS} fps")

samples = []
running = True


def grab():
    while running:
        ok, f = cap.read()
        t = time.perf_counter()
        if ok:
            h, w = f.shape[:2]
            samples.append((t, float(f[h // 4: 3 * h // 4, w // 4: 3 * w // 4].mean())))


th = threading.Thread(target=grab, daemon=True); th.start()
root = tk.Tk()
sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
root.overrideredirect(True); root.geometry(f"{sw}x{sh}+0+0")
root.configure(bg="black"); root.config(cursor="none"); root.attributes("-topmost", True)
root.update(); time.sleep(2.5)

flashes = []


def set_color(c):
    root.configure(bg=c); root.update_idletasks(); root.update()
    return time.perf_counter()


for i in range(N):
    set_color("black"); time.sleep(random.uniform(0.6, 0.9))
    flashes.append(set_color("white")); time.sleep(random.uniform(0.6, 0.9))
set_color("black"); time.sleep(0.5)
running = False; th.join(1); cap.release(); root.destroy()

s = samples
dark = statistics.median(b for t, b in s if t < flashes[0])
bright = statistics.median(b for t, b in s if any(f + 0.4 < t < f + 0.6 for f in flashes))
mid = (dark + bright) / 2
lat = []
for f in flashes:
    hit = next((t for t, b in s if t > f and b > mid), None)
    if hit is not None and hit - f < 0.5:
        lat.append((hit - f) * 1000)
fps = len(s) / (s[-1][0] - s[0][0])
lines = [f"label {label}: {FMT} {W}x{H}@{FPS}, {len(lat)}/{N} flashes detected, camera {fps:.1f} fps, dark {dark:.1f} bright {bright:.1f}",
         (f"latency ms: mean {statistics.mean(lat):.1f}  median {statistics.median(lat):.1f}  stdev {statistics.pstdev(lat):.1f}  "
          f"min {min(lat):.1f}  max {max(lat):.1f}") if lat else "no flashes detected (is the camera pointed at the screen?)",
         "per flash: " + " ".join(f"{v:.0f}" for v in lat)]
print("\n".join(lines))
os.makedirs(os.path.join(os.path.dirname(__file__), "..", "dumps"), exist_ok=True)
out = os.path.join(os.path.dirname(__file__), "..", "dumps", f"latency-{label}-{time.strftime('%Y%m%d-%H%M%S')}.txt")
open(out, "w").write("\n".join(lines) + "\n")
print("saved", os.path.abspath(out))
