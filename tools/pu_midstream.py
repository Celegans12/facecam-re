# Live test: do standard UVC Processing Unit changes (contrast, saturation, sharpness) take effect while streaming,
# or only after the stream restarts (ISP copies them only at stream start, isp-firmware.md Round 4)?
# Safe: standard PU SET_CUR (RAM only, no flash; same as any webcam app), original values restored at the end.
#   tools/.venv/Scripts/python.exe -I tools/pu_midstream.py [cam index]
import sys, time, statistics
import cv2
import numpy as np

CAM = int(sys.argv[1]) if len(sys.argv) > 1 else 1
PROPS = {"contrast": (cv2.CAP_PROP_CONTRAST, 10, 0), "saturation": (cv2.CAP_PROP_SATURATION, 63, 0),
         "sharpness": (cv2.CAP_PROP_SHARPNESS, 4, 0)}


def open_cam():
    c = cv2.VideoCapture(CAM, cv2.CAP_DSHOW)
    c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"UYVY"))
    c.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); c.set(cv2.CAP_PROP_FRAME_HEIGHT, 720); c.set(cv2.CAP_PROP_FPS, 60)
    return c


def metric(name, f):
    if name == "contrast":
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY); return float(g.std())
    if name == "saturation":
        return float(cv2.cvtColor(f, cv2.COLOR_BGR2HSV)[:, :, 1].mean())
    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY); return float(cv2.Laplacian(g, cv2.CV_64F).var())


def measure(c, name, secs=1.5):
    vals, t0 = [], time.time()
    while time.time() - t0 < secs:
        ok, f = c.read()
        if ok:
            vals.append(metric(name, f))
    return statistics.median(vals[-30:]) if vals else float("nan")


cap = open_cam()
for _ in range(60):
    cap.read()
orig = {n: cap.get(p) for n, (p, hi, lo) in PROPS.items()}
print("original:", orig)
results = []
try:
    for name, (prop, hi, lo) in PROPS.items():
        base = measure(cap, name)
        cap.set(prop, hi); m_hi = measure(cap, name)
        cap.set(prop, lo); m_lo = measure(cap, name)
        # restart the stream with the low value still set, to see whether it applies at stream start
        cap.release(); cap = open_cam()
        for _ in range(60):
            cap.read()
        m_lo_restart = measure(cap, name)
        cap.set(prop, orig[name]); m_back = measure(cap, name)
        line = (f"{name:10s} orig={orig[name]:.0f}: base {base:.1f} | set {hi} mid-stream -> {m_hi:.1f} | set {lo} mid-stream -> {m_lo:.1f}"
                f" | after restart with {lo} -> {m_lo_restart:.1f} | restored {orig[name]:.0f} mid-stream -> {m_back:.1f}")
        print(line); results.append(line)
finally:
    for name, (prop, hi, lo) in PROPS.items():
        cap.set(prop, orig[name])
    print("restored:", {n: cap.get(p) for n, (p, hi, lo) in PROPS.items()})
    cap.release()
