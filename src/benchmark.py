"""Замер нагрузки системы при тестовых задачах -> CSV + сводка (для раздела отчёта).
   python benchmark.py --detector hog --seconds 60 [--video test.mp4]
Требует: psutil"""
import argparse, csv, subprocess, time
import cv2, psutil
import config as C
from detectors import make_detector


def cpu_temp():
    try:
        return float(subprocess.check_output(["vcgencmd", "measure_temp"]).decode()
                     .split("=")[1].split("'")[0])
    except Exception:
        return float("nan")


ap = argparse.ArgumentParser()
ap.add_argument("--detector", choices=["face", "hog", "mobilenet"], default=C.DETECTOR_DEFAULT); ap.add_argument("--seconds", type=int, default=60)
ap.add_argument("--video"); ap.add_argument("--camera", type=int, default=0)
a = ap.parse_args()
det = make_detector(a.detector)
cap = cv2.VideoCapture(a.video if a.video else a.camera)
psutil.cpu_percent(None)
rows, n, t_start, t_log, lat = [], 0, time.time(), time.time(), []
while time.time() - t_start < a.seconds:
    ok, f = cap.read()
    if not ok:
        if a.video:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue
        break
    t = time.time(); det.detect(cv2.resize(f, (C.PROC_W, C.PROC_H))); lat.append(time.time() - t); n += 1
    if time.time() - t_log >= 1:
        rows.append([round(time.time() - t_start), psutil.cpu_percent(),
                     psutil.virtual_memory().percent, cpu_temp(), n]); n = 0; t_log = time.time()
name = f"bench_{a.detector}.csv"
with open(name, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["t_s", "cpu_%", "ram_%", "temp_C", "fps"]); w.writerows(rows)
avg = lambda i: sum(r[i] for r in rows) / len(rows)
print(f"{det.name}: FPS={avg(4):.1f} CPU={avg(1):.0f}% RAM={avg(2):.0f}% T={avg(3):.0f}C "
      f"latency={1000*sum(lat)/len(lat):.0f} ms -> {name}")
