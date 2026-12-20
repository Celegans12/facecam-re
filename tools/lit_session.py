# One-shot runner for the live tests that need a lit scene (camera pointed at the monitor showing the desktop).
# 1. checks the picture is lit; 2. PU mid-stream test (pu_midstream.py, restores values);
# 3. XU 18 noise-reduction A/B (tools/xu18, allowlisted 0/1, original restored) measured as temporal noise;
# 4. glass-to-glass latency (latency_flash.py) for UYVY/MJPG 1080p60 and 720p60.
#   tools/.venv/Scripts/python.exe -I tools/lit_session.py [cam index]
import os, subprocess, sys, time, statistics
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
CAM = sys.argv[1] if len(sys.argv) > 1 else "1"
XU18 = os.path.join(HERE, "xu18", "bin", "Release", "net8.0-windows", "xu18.exe")


def open_cam():
    c = cv2.VideoCapture(int(CAM), cv2.CAP_DSHOW)
    c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"UYVY"))
    c.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); c.set(cv2.CAP_PROP_FRAME_HEIGHT, 720); c.set(cv2.CAP_PROP_FPS, 60)
    for _ in range(60):
        c.read()
    return c


def temporal_noise(c, n=60):
    prev, vals = None, []
    for _ in range(n):
        ok, f = c.read()
        if not ok:
            continue
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is not None:
            vals.append(float(np.abs(g - prev).mean()))
        prev = g
    return statistics.median(vals)


def xu18(*args):
    r = subprocess.run([XU18, *args], capture_output=True, text=True)
    print("  ", r.stdout.strip())
    return r.stdout


c = open_cam()
ok, f = c.read()
mean = float(f.mean()) if ok else 0.0
print(f"scene mean brightness {mean:.1f}")
if mean < 20:
    c.release()
    sys.exit("scene too dark: point the Facecam at the lit monitor and run again")

print("== XU 18 noise reduction A/B (temporal noise, lower = smoother)")
orig = xu18("get")
if "hr 0x00000000" not in orig:
    print("   XU 18 GET failed: original value unknown, skipping the A/B test (never guess a restore value)")
    c.release(); orig = None
orig_val = "1" if orig and "value 1" in orig else "0"
if orig is not None:
    try:
        base = temporal_noise(c)
        xu18("set", "1"); time.sleep(0.5); on = temporal_noise(c)
        xu18("set", "0"); time.sleep(0.5); off = temporal_noise(c)
        print(f"   original {orig_val}: base {base:.3f} | NR=1 {on:.3f} | NR=0 {off:.3f}")
    finally:
        xu18("set", orig_val)   # restore while still streaming
        c.release()

print("== PU mid-stream test")
subprocess.run([PY, "-I", os.path.join(HERE, "pu_midstream.py"), CAM])

print("== latency (screen will flash black/white)")
for fmt, w, h in (("UYVY", 1920, 1080), ("UYVY", 1280, 720), ("MJPG", 1920, 1080), ("MJPG", 1280, 720)):
    subprocess.run([PY, "-I", os.path.join(HERE, "latency_flash.py"), f"{fmt.lower()}{h}p60", "30", fmt, str(w), str(h), "60", CAM])
