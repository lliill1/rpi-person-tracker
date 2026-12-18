"""Мини-сервер (только стандартная библиотека): MJPEG-поток и JSON-статус по локальной сети.
   /            - страница просмотра
   /stream.mjpg - видеопоток
   /status      - JSON {person, angle, led, tracking, fps, detector}
   /cmd?tracking=0|1, /cmd?center=1 - удалённое управление (то же, что кнопка)"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import cv2

PAGE = b"""<html><body style='background:#111;color:#eee;font-family:sans-serif'>
<h3>Raspberry Pi face / person tracker</h3><img src='/stream.mjpg' style='max-width:95%'>
<pre id=s></pre><script>setInterval(()=>fetch('/status').then(r=>r.text()).then(t=>s.textContent=t),500)</script>
</body></html>"""


class Shared:
    def __init__(self):
        self.lock = threading.Lock()
        self.jpeg = None
        self.status = {}
        self.commands = []   # очередь команд от сети

    def update(self, frame, status):
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        with self.lock:
            if ok:
                self.jpeg = buf.tobytes()
            self.status = status


def start(shared: Shared, host, port):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                self.send_response(200); self.send_header("Content-Type", "text/html")
                self.end_headers(); self.wfile.write(PAGE)
            elif u.path == "/status":
                with shared.lock:
                    body = json.dumps(shared.status).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json")
                self.end_headers(); self.wfile.write(body)
            elif u.path == "/cmd":
                q = parse_qs(u.query)
                with shared.lock:
                    shared.commands.append({k: v[0] for k, v in q.items()})
                self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
            elif u.path == "/stream.mjpg":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        with shared.lock:
                            jpg = shared.jpeg
                        if jpg:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                                             + jpg + b"\r\n")
                        time.sleep(0.05)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self.send_response(404); self.end_headers()

    srv = ThreadingHTTPServer((host, port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
