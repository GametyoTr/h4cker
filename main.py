import collections
import os
import platform
import queue
import random
import shutil
import socket
import subprocess
import threading
import time

import cv2
import numpy as np

try:
    import mediapipe as mp
    HAVE_MEDIAPIPE = True
except ImportError:
    HAVE_MEDIAPIPE = False

try:
    import sounddevice as sd
    HAVE_SOUNDDEVICE = True
except ImportError:
    HAVE_SOUNDDEVICE = False

# İsteğe bağlı: yalnızca kendi kameran veya açık/kamuya açık test akışı URL'si
OPEN_STREAM_URL = os.environ.get("GHOSTSHELL_STREAM_URL", "").strip()

log_queue = queue.Queue()
log_lines = collections.deque(maxlen=18)
mic_level = 0.0
scan_results = []  # [(ip, latency_ms, open_ports)]
scan_in_progress = False
nearest_ip = None
nearest_latency_ms = None
wifi_info_text = "SSID: bilinmiyor"


def log(msg):
    ts = time.strftime("%H:%M:%S")
    log_queue.put(f"[{ts}] {msg}")


def get_local_subnet():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
    except Exception:
        local_ip = "127.0.0.1"
    finally:
        s.close()
    parts = local_ip.split(".")
    if len(parts) == 4:
        return local_ip, ".".join(parts[:3])
    return "127.0.0.1", "127.0.0"


def detect_wifi_info():
    """Varsa Termux:API veya sistem araçlarından mevcut ağ/SSID bilgisini alır."""
    global wifi_info_text
    if shutil.which("termux-wifi-connectioninfo"):
        try:
            res = subprocess.run(
                ["termux-wifi-connectioninfo"],
                capture_output=True,
                text=True,
                timeout=3.0,
            )
            if res.returncode == 0 and res.stdout.strip():
                line = " ".join(res.stdout.split())
                wifi_info_text = line[:48]
                log(f"Wi-Fi bilgisi: {wifi_info_text}")
                return
        except Exception:
            pass

    if shutil.which("iwgetid"):
        try:
            res = subprocess.run(["iwgetid", "-r"], capture_output=True, text=True, timeout=2.0)
            ssid = res.stdout.strip()
            if ssid:
                wifi_info_text = f"SSID: {ssid}"
                log(f"Wi-Fi bilgisi: {wifi_info_text}")
                return
        except Exception:
            pass

    wifi_info_text = "SSID: izin/arac yok (yerel /24 aktif)"


def ping_host(ip, timeout_ms=250):
    system = platform.system().lower()
    if "windows" in system:
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
    else:
        timeout_sec = max(1, (timeout_ms + 999) // 1000)
        cmd = ["ping", "-c", "1", "-W", str(timeout_sec), ip]
    try:
        start = time.time()
        res = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        )
        elapsed = (time.time() - start) * 1000.0
        if res.returncode == 0:
            return elapsed
    except Exception:
        pass
    return None


CAMERA_PORTS = {
    554: "RTSP",
    80: "HTTP",
    8080: "HTTP-alt",
    8000: "HTTP-8000",
    37777: "Dahua",
    8899: "Hikvision",
}


def check_port(ip, port, timeout=0.25):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex((ip, port)) == 0
    except Exception:
        return False


def scan_network_thread():
    global scan_in_progress, scan_results, nearest_ip, nearest_latency_ms
    scan_in_progress = True
    scan_results = []
    try:
        detect_wifi_info()
        local_ip, prefix = get_local_subnet()
        log(f"Yerel ag: {prefix}.0/24 (IP: {local_ip})")

        found = []
        for i in range(1, 255):
            ip = f"{prefix}.{i}"
            lat = ping_host(ip, timeout_ms=200)
            if lat is not None:
                open_ports = [p for p, _ in CAMERA_PORTS.items() if check_port(ip, p, timeout=0.2)]
                found.append((ip, lat, open_ports))
                tag = f" portlar={open_ports}" if open_ports else ""
                log(f"Aktif: {ip} ({lat:.1f}ms){tag}")

        scan_results = found
        if found:
            found.sort(key=lambda x: x[1])
            nearest_ip = found[0][0]
            nearest_latency_ms = found[0][1]
            log(f"En yakin (dusuk gecikme): {nearest_ip} ({nearest_latency_ms:.1f}ms)")
        else:
            nearest_ip = None
            nearest_latency_ms = None
            log("Aktif cihaz bulunamadi.")
    except Exception as e:
        log(f"Tarama hatasi: {e}")
    finally:
        scan_in_progress = False


def start_scan():
    if not scan_in_progress:
        threading.Thread(target=scan_network_thread, daemon=True).start()
        log("Ag taramasi baslatildi...")
    else:
        log("Tarama zaten devam ediyor.")


def try_open_configured_stream(url):
    """Yalnızca kullanıcının açıkça tanımladığı açık/yerel akış URL'sini test eder."""
    if not url:
        log("GHOSTSHELL_STREAM_URL ayarlanmamis (acik/yerel akis URL'si verilebilir).")
        return None
    try:
        cap = cv2.VideoCapture(url)
        if cap.isOpened():
            ret, frame = cap.read()
            if ret and frame is not None:
                log(f"Acik akis baglantisi basarili: {url}")
                return cap
        cap.release()
        log(f"Akis okunamadi: {url}")
    except Exception as e:
        log(f"Akis hatasi: {e}")
    return None


def start_mic_stream():
    if not HAVE_SOUNDDEVICE:
        log("sounddevice yok -> mikrofon pasif")
        return

    def callback(indata, frames, time_info, status):
        global mic_level
        vol = float(np.linalg.norm(indata) / len(indata)) if len(indata) else 0.0
        mic_level = min(1.0, vol * 20.0)
        if mic_level > 0.55 and random.random() < 0.15:
            log(f"Ses algilandi ({mic_level:.2f})")

    try:
        stream = sd.InputStream(callback=callback, channels=1, samplerate=16000, blocksize=1024)
        stream.start()
        log("Mikrofon aktif")
    except Exception as e:
        log(f"Mikrofon acilamadi: {e}")


class CameraSource:
    def __init__(self, width=640, height=480, min_interval=0.7):
        self.width = width
        self.height = height
        self.min_interval = min_interval
        self.last_capture = 0.0
        self.last_frame = None
        self.has_termux_cam = shutil.which("termux-camera-photo") is not None
        self.stream_cap = try_open_configured_stream(OPEN_STREAM_URL)
        tmp_dir = "/data/data/com.termux/files/usr/tmp"
        if not os.path.isdir(tmp_dir):
            tmp_dir = "/tmp"
        os.makedirs(tmp_dir, exist_ok=True)
        self.temp_path = os.path.join(tmp_dir, "ghostshell_frame.jpg")

    def _fallback_frame(self):
        img = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        cv2.putText(
            img,
            "YEREL / SANAL GORUNTU",
            (24, self.height // 2 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 220, 80),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            img,
            "termux-api veya GHOSTSHELL_STREAM_URL",
            (24, self.height // 2 + 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 160, 60),
            1,
            cv2.LINE_AA,
        )
        return img

    def read(self):
        if self.stream_cap is not None and self.stream_cap.isOpened():
            ret, frame = self.stream_cap.read()
            if ret and frame is not None:
                return True, cv2.resize(frame, (self.width, self.height))

        now = time.time()
        if self.last_frame is not None and (now - self.last_capture) < self.min_interval:
            return True, self.last_frame.copy()

        self.last_capture = now
        if self.has_termux_cam:
            try:
                if os.path.exists(self.temp_path):
                    os.remove(self.temp_path)
            except OSError:
                pass

            try:
                res = subprocess.run(
                    ["termux-camera-photo", "-c", "0", self.temp_path],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5.0,
                )
                if res.returncode == 0 and os.path.exists(self.temp_path):
                    img = cv2.imread(self.temp_path)
                    if img is not None and img.size > 0:
                        resized = cv2.resize(img, (self.width, self.height))
                        self.last_frame = resized
                        return True, resized.copy()
            except Exception:
                pass

        frame = self._fallback_frame()
        self.last_frame = frame
        return True, frame.copy()

    def release(self):
        if self.stream_cap is not None:
            try:
                self.stream_cap.release()
            except Exception:
                pass
        try:
            if os.path.exists(self.temp_path):
                os.remove(self.temp_path)
        except OSError:
            pass


class MatrixRain:
    def __init__(self, w, h, font_size=16):
        self.w = max(64, w)
        self.h = max(64, h)
        self.font_size = font_size
        self.cols = max(1, self.w // font_size)
        self.drops = [random.randint(0, max(1, self.h // font_size)) for _ in range(self.cols)]
        self.chars = "0123456789ABCDEF$#@&*+-=<>?"

    def resize(self, w, h):
        self.w = max(64, w)
        self.h = max(64, h)
        self.cols = max(1, self.w // self.font_size)
        self.drops = [random.randint(0, max(1, self.h // font_size)) for _ in range(self.cols)]

    def render(self, canvas):
        overlay = np.zeros_like(canvas)
        for i in range(self.cols):
            ch = random.choice(self.chars)
            x = i * self.font_size
            y = self.drops[i] * self.font_size
            if 0 <= y < self.h:
                cv2.putText(overlay, ch, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 90), 1, cv2.LINE_AA)
            self.drops[i] += 1
            if y > self.h and random.random() > 0.975:
                self.drops[i] = 0
        canvas[:] = cv2.addWeighted(canvas, 0.85, overlay, 1.0, 0)


def main():
    local_ip, prefix = get_local_subnet()
    log("GHOSTSHELL baslatiliyor...")
    log(f"Yerel IP: {local_ip} | Ag: {prefix}.0/24")
    detect_wifi_info()

    w, h = 640, 480
    cam = CameraSource(width=w, height=h, min_interval=0.7)
    rain = MatrixRain(w, h)
    draw_layer = np.zeros((h, w, 3), dtype=np.uint8)

    hands = None
    if HAVE_MEDIAPIPE:
        try:
            mp_hands = mp.solutions.hands
            hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.6, min_tracking_confidence=0.5)
            log("MediaPipe el takibi aktif")
        except Exception as e:
            log(f"MediaPipe baslatilamadi: {e}")

    start_mic_stream()
    prev_finger = None

    gui_available = False
    window_name = "GHOSTSHELL"
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen" or os.environ.get("DISPLAY"):
        try:
            cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
            gui_available = True
        except Exception as e:
            log(f"GUI yok, headless mod: {e}")

    log("[s] tara | [c] temizle | [q] cikis")

    try:
        while True:
            ret, frame = cam.read()
            if not ret or frame is None:
                time.sleep(0.1)
                continue

            frame = cv2.flip(frame, 1)
            fh, fw = frame.shape[:2]
            if (fw, fh) != (w, h):
                w, h = fw, fh
                rain.resize(w, h)
                draw_layer = np.zeros((h, w, 3), dtype=np.uint8)

            canvas = np.zeros((h, w, 3), dtype=np.uint8)
            rain.render(canvas)

            cam_w = max(80, w // 4)
            cam_h = max(60, h // 4)
            cam_small = cv2.resize(frame, (cam_w, cam_h))
            green_tint = np.zeros_like(cam_small)
            green_tint[:, :, 1] = cam_small[:, :, 1]
            canvas[10 : 10 + cam_h, 10 : 10 + cam_w] = green_tint
            cv2.rectangle(canvas, (10, 10), (10 + cam_w, 10 + cam_h), (0, 255, 90), 1)

            if hands is not None:
                try:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    res = hands.process(rgb)
                    if res.multi_hand_landmarks:
                        for lm in res.multi_hand_landmarks:
                            tip = lm.landmark[8]
                            fx, fy = int(tip.x * w), int(tip.y * h)
                            cv2.circle(canvas, (fx, fy), 8, (57, 255, 20), -1)
                            if prev_finger is not None:
                                cv2.line(draw_layer, prev_finger, (fx, fy), (57, 255, 20), 3)
                            prev_finger = (fx, fy)
                    else:
                        prev_finger = None
                except Exception:
                    prev_finger = None
                draw_layer = (draw_layer * 0.985).astype(np.uint8)
                canvas = cv2.add(canvas, draw_layer)

            bar_w = int(200 * mic_level)
            cv2.rectangle(canvas, (10, h - 40), (210, h - 20), (0, 60, 20), -1)
            cv2.rectangle(canvas, (10, h - 40), (10 + bar_w, h - 20), (57, 255, 20), -1)
            cv2.putText(canvas, "SES SEVIYESI", (10, h - 45), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 90), 1)

            cv2.putText(canvas, "GHOSTSHELL", (max(10, w // 2 - 80), 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (57, 255, 20), 2)
            status_txt = f"en yakin: {nearest_ip} ({nearest_latency_ms:.1f}ms)" if nearest_ip else wifi_info_text
            cv2.putText(canvas, status_txt[:45], (max(10, w // 2 - 120), 55), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 90), 1)

            while not log_queue.empty():
                item = log_queue.get()
                log_lines.append(item)
                print(item, flush=True)

            panel_x = max(10, w - 430)
            panel_h = 10 + 20 * len(log_lines) + 10
            cv2.rectangle(canvas, (panel_x, 10), (w - 10, 10 + panel_h), (0, 20, 8), -1)
            cv2.rectangle(canvas, (panel_x, 10), (w - 10, 10 + panel_h), (0, 255, 90), 1)
            for idx, line in enumerate(log_lines):
                text = line if len(line) < 60 else line[:57] + "..."
                cv2.putText(canvas, text, (panel_x + 6, 28 + idx * 20), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 90), 1, cv2.LINE_AA)

            cv2.putText(canvas, "[s] tara  [c] temizle  [q] cikis", (10, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 180, 60), 1)

            if gui_available:
                try:
                    cv2.imshow(window_name, canvas)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q"):
                        break
                    elif key == ord("s"):
                        start_scan()
                    elif key == ord("c"):
                        draw_layer[:] = 0
                except Exception as e:
                    gui_available = False
                    log(f"GUI hatasi: {e}")
                    time.sleep(0.5)
            else:
                time.sleep(0.5)

    except KeyboardInterrupt:
        pass
    finally:
        if hands is not None:
            try:
                hands.close()
            except Exception:
                pass
        cam.release()
        if gui_available:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass


if __name__ == "__main__":
    main()
