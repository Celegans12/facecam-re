# Delivered frame rate and frame-interval jitter for every Facecam video mode (normal capture only).
#   tools/.venv/Scripts/python.exe -I tools/mode_fps.py [cam index] [seconds per mode]
import sys, time, statistics
import cv2
CAM = int(sys.argv[1]) if len(sys.argv) > 1 else 1
SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 4
for fmt in ("UYVY", "MJPG"):
    for (w, h) in ((1920, 1080), (1280, 720), (960, 540)):
        for fps in (60, 30):
            c = cv2.VideoCapture(CAM, cv2.CAP_DSHOW)
            c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fmt))
            c.set(cv2.CAP_PROP_FRAME_WIDTH, w); c.set(cv2.CAP_PROP_FRAME_HEIGHT, h); c.set(cv2.CAP_PROP_FPS, fps)
            t_open = time.perf_counter(); ok, _ = c.read(); first = (time.perf_counter() - t_open) * 1000
            for _ in range(20): c.read()
            ts = []; t0 = time.perf_counter()
            while time.perf_counter() - t0 < SECS:
                ok, f = c.read()
                if ok: ts.append(time.perf_counter())
            got = f"{int(c.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(c.get(cv2.CAP_PROP_FRAME_HEIGHT))}"
            c.release()
            d = [(b - a) * 1000 for a, b in zip(ts, ts[1:])]
            rate = (len(ts) - 1) / (ts[-1] - ts[0]) if len(ts) > 1 else 0
            print(f"{fmt} {w}x{h}@{fps}: got {got}, {rate:6.2f} fps, interval median {statistics.median(d):5.2f} ms "
                  f"p95 {sorted(d)[int(len(d)*0.95)]:5.2f} max {max(d):6.2f}, first frame after open {first:6.0f} ms")
