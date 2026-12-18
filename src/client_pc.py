"""Клиент на втором устройстве (ПК/ноутбук в той же сети): показывает поток и статус Raspberry Pi.
   python client_pc.py 192.168.1.50                    - просмотр
   python client_pc.py 192.168.1.50 --cmd tracking=0   - команда (пауза слежения)
   python client_pc.py 192.168.1.50 --cmd center=1     - вернуть серво в центр"""
import argparse, json, time, urllib.request
import cv2

ap = argparse.ArgumentParser()
ap.add_argument("ip"); ap.add_argument("--port", type=int, default=8000)
ap.add_argument("--cmd")
a = ap.parse_args()
base = f"http://{a.ip}:{a.port}"
if a.cmd:
    print(urllib.request.urlopen(f"{base}/cmd?{a.cmd}", timeout=3).read()); raise SystemExit
cap = cv2.VideoCapture(f"{base}/stream.mjpg")
last = 0; st = {}
while True:
    ok, f = cap.read()
    if not ok: break
    if time.time() - last > 0.5:
        try: st = json.loads(urllib.request.urlopen(f"{base}/status", timeout=1).read())
        except Exception: pass
        last = time.time(); print(st)
    cv2.imshow("Raspberry Pi stream (q - exit)", f)
    if cv2.waitKey(1) & 0xFF == ord("q"): break
