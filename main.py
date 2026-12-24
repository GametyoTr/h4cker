import collections
import concurrent.futures
import json
import os
import platform
import random
import socket
import subprocess
import threading
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.camera import Camera
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.utils import platform as kivy_platform

# Genişletilmiş port listesi (kamera, web, medya, IoT ve ağ servisleri)
TARGET_PORTS = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    53: "DNS",
    80: "HTTP",
    135: "RPC",
    139: "NetBIOS",
    443: "HTTPS",
    445: "SMB",
    554: "RTSP-CAM",
    1883: "MQTT",
    1900: "SSDP/UPnP",
    3389: "RDP",
    5000: "UPnP/API",
    5353: "mDNS",
    8000: "HTTP-8000",
    8008: "HTTP-8008",
    8080: "HTTP-8080",
    8443: "HTTPS-8443",
    8899: "CAM-8899",
    9000: "Stream-9000",
    37777: "DVR/NVR-37777",
}

CAMERA_LIKE_PORTS = {80, 443, 554, 1900, 8000, 8008, 8080, 8443, 8899, 9000, 37777}

MATRIX_CHARSETS = {
    "HEX": "0123456789ABCDEF",
    "BIN": "01",
    "SYM": "$#@&*+-=<>?/%!~",
    "MIX": "0123456789ABCDEF$#@&*+-=<>?",
    "TERM": "0123456789abcdef:/[]{}()_+-*",
}

PALETTES = [
    ("GREEN", (0.0, 1.0, 0.35, 1.0), (0.22, 1.0, 0.08, 1.0)),
    ("CYAN", (0.0, 0.9, 1.0, 1.0), (0.3, 1.0, 1.0, 1.0)),
    ("AMBER", (1.0, 0.72, 0.0, 1.0), (1.0, 0.88, 0.2, 1.0)),
]

DRAW_COLORS = [
    ("NEON-GREEN", (0.22, 1.0, 0.08, 0.92)),
    ("CYAN", (0.0, 0.95, 1.0, 0.92)),
    ("LIME", (0.65, 1.0, 0.15, 0.92)),
    ("AMBER", (1.0, 0.75, 0.05, 0.92)),
]


def get_local_subnet():
    """Cihazın kendi yerel IP'sini ve /24 alt ağ önekini döndürür."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(1.0)
        sock.connect(("8.8.8.8", 80))
        local_ip = sock.getsockname()[0]
    except Exception:
        try:
            hostname = socket.gethostname()
            local_ip = socket.gethostbyname(hostname)
        except Exception:
            local_ip = "127.0.0.1"
    finally:
        try:
            sock.close()
        except Exception:
            pass

    parts = local_ip.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        return local_ip, ".".join(parts[:3])
    return "127.0.0.1", "127.0.0"


def ping_host(ip, timeout_ms=250):
    """İşletim sistemi ping komutuyla gecikmeyi (ms) ölçer."""
    sys_name = platform.system().lower()
    if "windows" in sys_name:
        cmd = ["ping", "-n", "1", "-w", str(max(50, int(timeout_ms))), ip]
        proc_timeout = max(1.0, timeout_ms / 1000.0 + 1.0)
    else:
        timeout_sec = max(1, (int(timeout_ms) + 999) // 1000)
        cmd = ["ping", "-c", "1", "-W", str(timeout_sec), ip]
        proc_timeout = float(timeout_sec) + 1.2

    try:
        start = time.monotonic()
        res = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=proc_timeout,
        )
        elapsed_ms = (time.monotonic() - start) * 1000.0
        if res.returncode == 0:
            return round(elapsed_ms, 1)
    except Exception:
        pass
    return None


def check_port(ip, port, timeout=0.22):
    """Belirtilen IP ve TCP portunun açık olup olmadığını kontrol eder."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            return s.connect_ex((ip, port)) == 0
    except Exception:
        return False


def scan_host_ports(ip, ports=None, timeout=0.2):
    """Tek bir cihaz için açık portları ve açıklamalarını döndürür."""
    port_map = ports or TARGET_PORTS
    open_list = []
    for port, label in port_map.items():
        if check_port(ip, port, timeout=timeout):
            open_list.append((port, label))
    return open_list


class GhostShellController:
    """Ağ tarama, istatistik, geçmiş ve raporlama durumunu yönetir."""

    def __init__(self, log_fn, ui_update_fn):
        self.log = log_fn
        self.ui_update = ui_update_fn
        self.lock = threading.Lock()

        self.scanning = False
        self.cancel_requested = False
        self.progress = 0.0  # 0.0 - 1.0
        self.scanned_count = 0
        self.total_hosts = 254
        self.auto_rescan = False
        self.ping_timeout_ms = 220
        self.port_timeout_sec = 0.20
        self.latency_warn_ms = 120.0
        self.max_workers = 24

        self.local_ip, self.subnet_prefix = get_local_subnet()
        self.gateway_guess = f"{self.subnet_prefix}.1"
        self.gateway_alive = None

        self.active_hosts = []  # list of dict: ip, latency, ports, cam_ports
        self.nearest_host = None
        self.second_nearest_host = None
        self.avg_latency_ms = None
        self.min_latency_ms = None
        self.max_latency_ms = None
        self.last_scan_duration_sec = 0.0
        self.scan_history = collections.deque(maxlen=10)
        self.last_report_path = None

    def refresh_network_identity(self):
        ip, prefix = get_local_subnet()
        changed = (ip != self.local_ip) or (prefix != self.subnet_prefix)
        self.local_ip = ip
        self.subnet_prefix = prefix
        self.gateway_guess = f"{prefix}.1"
        if changed:
            self.log(f"Ag kimligi guncellendi: {ip} ({prefix}.0/24)", level="WARN")
        return changed

    def toggle_auto_rescan(self):
        self.auto_rescan = not self.auto_rescan
        state = "ACIK" if self.auto_rescan else "KAPALI"
        self.log(f"Otomatik tekrar tarama: {state}")
        return self.auto_rescan

    def cycle_ping_timeout(self):
        presets = [150, 220, 400, 700]
        idx = (presets.index(self.ping_timeout_ms) + 1) % len(presets) if self.ping_timeout_ms in presets else 0
        self.ping_timeout_ms = presets[idx]
        self.log(f"Ping zaman asimi: {self.ping_timeout_ms}ms")

    def cycle_latency_threshold(self):
        presets = [60.0, 120.0, 250.0]
        idx = (presets.index(self.latency_warn_ms) + 1) % len(presets) if self.latency_warn_ms in presets else 0
        self.latency_warn_ms = presets[idx]
        self.log(f"Gecikme uyari esigi: {self.latency_warn_ms:.0f}ms")

    def start_scan(self, start_octet=1, end_octet=254):
        with self.lock:
            if self.scanning:
                self.log("Tarama zaten devam ediyor.", level="WARN")
                return False
            self.scanning = True
            self.cancel_requested = False
            self.progress = 0.0
            self.scanned_count = 0

        s_oct = max(1, min(254, int(start_octet)))
        e_oct = max(s_oct, min(254, int(end_octet)))
        self.total_hosts = e_oct - s_oct + 1

        self.refresh_network_identity()
        self.log(
            f"Yerel /24 tarama basladi: {self.subnet_prefix}.{s_oct}-{e_oct} (timeout={self.ping_timeout_ms}ms)",
            level="SCAN",
        )
        threading.Thread(target=self._scan_worker, args=(s_oct, e_oct), daemon=True).start()
        return True

    def stop_scan(self):
        with self.lock:
            if self.scanning:
                self.cancel_requested = True
                self.log("Tarama iptal istegi gonderildi...", level="WARN")

    def probe_single_ip(self, ip):
        """Tek bir yerel IP için ping ve port kontrolü yapar."""
        def _worker():
            lat = ping_host(ip, timeout_ms=self.ping_timeout_ms)
            if lat is None:
                self.log(f"Hedef {ip} ping yaniti vermedi.", level="WARN")
                return
            ports = scan_host_ports(ip, timeout=self.port_timeout_sec)
            p_nums = [p for p, _ in ports]
            self.log(f"Probe {ip}: {lat:.1f}ms | Acik portlar: {p_nums or 'yok'}", level="OK")

        threading.Thread(target=_worker, daemon=True).start()

    def _probe_one_host(self, ip):
        if self.cancel_requested:
            return None
        lat = ping_host(ip, timeout_ms=self.ping_timeout_ms)
        if lat is None or self.cancel_requested:
            return None
        ports = scan_host_ports(ip, timeout=self.port_timeout_sec)
        cam_ports = [p for p, _ in ports if p in CAMERA_LIKE_PORTS]
        return {
            "ip": ip,
            "latency": lat,
            "ports": ports,
            "cam_ports": cam_ports,
        }

    def _scan_worker(self, start_octet, end_octet):
        t0 = time.monotonic()
        found = []
        gw_lat = None
        try:
            gw_lat = ping_host(self.gateway_guess, timeout_ms=self.ping_timeout_ms)
            self.gateway_alive = gw_lat is not None

            ips = [f"{self.subnet_prefix}.{i}" for i in range(start_octet, end_octet + 1)]
            total = max(1, len(ips))

            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                future_to_ip = {pool.submit(self._probe_one_host, ip): ip for ip in ips}
                done_cnt = 0
                for fut in concurrent.futures.as_completed(future_to_ip):
                    done_cnt += 1
                    self.scanned_count = done_cnt
                    self.progress = min(1.0, done_cnt / total)

                    if self.cancel_requested:
                        break

                    try:
                        item = fut.result()
                    except Exception:
                        item = None

                    if item is not None:
                        found.append(item)
                        p_str = ",".join(f"{p}({lbl})" for p, lbl in item["ports"]) if item["ports"] else "yok"
                        warn_tag = " [GECIKME!]" if item["latency"] > self.latency_warn_ms else ""
                        cam_tag = f" [MEDYA/WEB:{item['cam_ports']}]" if item["cam_ports"] else ""
                        self.log(f"{item['ip']} -> {item['latency']:.1f}ms | {p_str}{cam_tag}{warn_tag}", level="OK")

            found.sort(key=lambda x: x["latency"])
            latencies = [x["latency"] for x in found]

            self.active_hosts = found
            self.nearest_host = found[0] if len(found) >= 1 else None
            self.second_nearest_host = found[1] if len(found) >= 2 else None
            self.min_latency_ms = min(latencies) if latencies else None
            self.max_latency_ms = max(latencies) if latencies else None
            self.avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else None
            self.last_scan_duration_sec = round(time.monotonic() - t0, 2)

            summary = {
                "time": time.strftime("%H:%M:%S"),
                "subnet": f"{self.subnet_prefix}.0/24",
                "active": len(found),
                "nearest": self.nearest_host["ip"] if self.nearest_host else None,
                "nearest_ms": self.nearest_host["latency"] if self.nearest_host else None,
                "duration": self.last_scan_duration_sec,
            }
            self.scan_history.append(summary)

            if self.cancel_requested:
                self.log(f"Tarama durduruldu ({len(found)} aktif cihaz, {self.last_scan_duration_sec}s).", level="WARN")
            elif self.nearest_host:
                nh = self.nearest_host
                self.log(
                    f"En yakin cihaz: {nh['ip']} ({nh['latency']:.1f}ms) | Aktif: {len(found)} | Sure: {self.last_scan_duration_sec}s",
                    level="OK",
                )
            else:
                self.log(f"Aktif cihaz bulunamadi ({self.last_scan_duration_sec}s).", level="WARN")

        except Exception as e:
            self.log(f"Tarama hatasi: {e}", level="WARN")
        finally:
            with self.lock:
                self.scanning = False
                self.cancel_requested = False
            self.ui_update()

    def export_report(self):
        """Son tarama sonuçlarını JSON dosyasına yazar."""
        payload = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "local_ip": self.local_ip,
            "subnet": f"{self.subnet_prefix}.0/24",
            "gateway": self.gateway_guess,
            "gateway_alive": self.gateway_alive,
            "nearest_host": self.nearest_host,
            "second_nearest_host": self.second_nearest_host,
            "stats": {
                "active_count": len(self.active_hosts),
                "min_latency_ms": self.min_latency_ms,
                "avg_latency_ms": self.avg_latency_ms,
                "max_latency_ms": self.max_latency_ms,
                "duration_sec": self.last_scan_duration_sec,
            },
            "active_hosts": self.active_hosts,
            "history": list(self.scan_history),
        }
        base_dir = "/sdcard/Download" if os.path.isdir("/sdcard/Download") else os.getcwd()
        out_path = os.path.join(base_dir, f"ghostshell_scan_{int(time.time())}.json")
        try:
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            self.last_report_path = out_path
            self.log(f"Rapor kaydedildi: {os.path.basename(out_path)}", level="OK")
            return out_path
        except Exception as e:
            self.log(f"Rapor kayit hatasi: {e}", level="WARN")
            return None


class GhostShellHUD(FloatLayout):
    """Kivy terminal HUD, Matrix yağmuru, kamera penceresi, çizim ve log paneli."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.start_time = time.monotonic()
        self.fps_estimate = 0.0
        self._fps_frames = 0
        self._fps_last_t = time.monotonic()

        # Görsel ve etkileşim ayarları
        self.palette_idx = 0
        self.draw_color_idx = 0
        self.draw_width = 2.5
        self.drawing_enabled = True
        self.matrix_enabled = False
        self.scanlines_enabled = True
        self.hud_brackets_enabled = True
        self.camera_enabled = False
        self.log_filter = "ALL"  # ALL | OK | WARN | SCAN

        self.charset_keys = list(MATRIX_CHARSETS.keys())
        self.charset_idx = 3  # MIX
        self.font_size = 20
        self.drop_speed = 1.0
        self.matrix_alpha = 0.32
        self.cols = 0
        self.drops = []
        self.matrix_labels = []

        self.draw_lines = []
        self.current_line = None

        self.log_entries = collections.deque(maxlen=120)
        self.visible_log_count = 16

        self.controller = GhostShellController(self.log, self.sync_status_labels)

        # Arka plan ve tarama çizgileri
        with self.canvas.before:
            Color(0.0, 0.0, 0.0, 1.0)
            self.bg_rect = Rectangle(pos=self.pos, size=self.size)

            Color(0.0, 1.0, 0.35, 0.06)
            self.scanline_rects = []

        # HUD çerçeve çizgileri
        with self.canvas:
            self.hud_color = Color(0.0, 1.0, 0.35, 0.55)
            self.hud_lines = []

        self.main_layout = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8),
            size_hint=(0.97, 0.94),
            pos_hint={"x": 0.015, "y": 0.03},
        )

        header = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(46),
            spacing=dp(12),
        )
        self.title_label = Label(
            text="GHOSTSHELL",
            font_size="22sp",
            bold=True,
            color=(0.22, 1.0, 0.08, 1.0),
            size_hint_x=0.25,
            halign="left",
            valign="middle",
        )
        self.title_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.nearest_label = Label(
            text="EN YAKIN: --",
            font_size="13sp",
            color=(0.0, 1.0, 0.35, 1.0),
            size_hint_x=0.43,
            halign="left",
            valign="middle",
        )
        self.nearest_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.stats_label = Label(
            text="AKTIF: 0 | AVG: --",
            font_size="12sp",
            color=(0.0, 0.85, 0.3, 0.95),
            size_hint_x=0.32,
            halign="right",
            valign="middle",
        )
        self.stats_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        header.add_widget(self.title_label)
        header.add_widget(self.nearest_label)
        header.add_widget(self.stats_label)
        self.main_layout.add_widget(header)

        content = BoxLayout(
            orientation="horizontal",
            spacing=dp(10),
        )
        left_panel = BoxLayout(
            orientation="vertical",
            size_hint_x=0.38,
            spacing=dp(6),
        )
        self.cam_container = BoxLayout(
            orientation="vertical",
            size_hint=(1, 1),
        )
        self.camera_widget = None
        self.cam_status_label = None
        self._setup_camera()
        left_panel.add_widget(self.cam_container)
        content.add_widget(left_panel)

        right_panel = BoxLayout(
            orientation="vertical",
            size_hint_x=0.62,
            padding=(dp(10), dp(6)),
        )
        self.log_label = Label(
            text="GHOSTSHELL hazirlaniyor...",
            font_size="12sp",
            color=(0.0, 1.0, 0.35, 1.0),
            halign="left",
            valign="top",
        )
        self.log_label.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        right_panel.add_widget(self.log_label)
        content.add_widget(right_panel)
        self.main_layout.add_widget(content)

        button_rows = (
            (
                ("TARA", (0.0, 0.45, 0.18, 1.0), lambda: self.controller.start_scan()),
                ("DURDUR", (0.45, 0.15, 0.05, 1.0), lambda: self.controller.stop_scan()),
                ("GW PROBE", (0.0, 0.32, 0.25, 1.0), lambda: self.controller.probe_single_ip(self.controller.gateway_guess)),
                ("RAPOR", (0.0, 0.35, 0.2, 1.0), self._copy_and_save_report),
                ("OTO-TARA", (0.0, 0.28, 0.15, 1.0), self.controller.toggle_auto_rescan),
                ("KAMERA", (0.05, 0.28, 0.30, 1.0), self._toggle_camera),
            ),
            (
                ("SIL", (0.35, 0.1, 0.1, 1.0), self.clear_drawings),
                ("GERI AL", (0.2, 0.25, 0.1, 1.0), self.undo_last_line),
                ("RENK", (0.0, 0.35, 0.18, 1.0), self.cycle_draw_color),
                ("MATRIX", (0.0, 0.35, 0.18, 1.0), self.cycle_matrix_mode),
                ("LOG-FILTRE", (0.0, 0.28, 0.22, 1.0), self.cycle_log_filter),
            ),
        )
        for row_spec in button_rows:
            row = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(46),
                spacing=dp(6),
            )
            for text, color, callback in row_spec:
                button = Button(
                    text=text,
                    font_size="12sp",
                    background_normal="",
                    background_down="",
                    background_color=color,
                )
                button.bind(on_press=lambda _button, action=callback: action())
                row.add_widget(button)
            self.main_layout.add_widget(row)
        self.add_widget(self.main_layout)

        self.bind(size=self._on_layout_change, pos=self._on_layout_change)
        self._init_matrix()
        self._rebuild_scanlines()
        self._rebuild_hud_brackets()

        self.log(f"GHOSTSHELL hazir | IP: {self.controller.local_ip} | Alt ag: {self.controller.subnet_prefix}.0/24", level="OK")
        self.log("Ekrana dokunarak cizim yapabilir veya TARA ile yerel agi tarayabilirsin.", level="INFO")

        Clock.schedule_interval(self._tick_ui, 1.0 / 20.0)
        Clock.schedule_interval(self._periodic_maintenance, 5.0)

    def _setup_camera(self):
        self.cam_container.clear_widgets()
        if not self.camera_enabled:
            self.camera_widget = None
            self.cam_status_label = Label(
                text="YEREL KAMERA\nKAMERA dugmesiyle izin ver",
                font_size="14sp",
                color=(0.0, 0.8, 0.3, 1.0),
                halign="center",
                valign="middle",
            )
            self.cam_container.add_widget(self.cam_status_label)
            return
        try:
            cam = Camera(index=0, resolution=(640, 480), play=True)
            self.camera_widget = cam
            self.cam_container.add_widget(cam)
            self.log("Yerel kamera baslatildi.", level="OK")
        except Exception as e:
            self.camera_widget = None
            self.camera_enabled = False
            self.cam_status_label = Label(
                text=f"KAMERA BASLATILAMADI\n{str(e)[:100]}",
                font_size="12sp",
                color=(0.0, 0.85, 0.3, 1.0),
                halign="center",
                valign="middle",
            )
            self.cam_container.add_widget(self.cam_status_label)
            self.log(f"Kamera baslatma hatasi: {e}", level="WARN")

    def enable_camera(self):
        if self.camera_widget is not None:
            return
        self.camera_enabled = True
        self._setup_camera()

    def _toggle_camera(self, *_):
        if self.camera_widget is not None:
            self.camera_widget.play = False
            self.camera_widget = None
            self.camera_enabled = False
            self._setup_camera()
            self.log("Yerel kamera kapatildi.", level="INFO")
            return
        app = App.get_running_app()
        if app is not None:
            app.request_camera_permission()

    def _on_layout_change(self, *args):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size
        self._init_matrix()
        self._rebuild_scanlines()
        self._rebuild_hud_brackets()

    def _rebuild_scanlines(self):
        with self.canvas.before:
            for r in self.scanline_rects:
                self.canvas.before.remove(r)
            self.scanline_rects.clear()
            if not self.scanlines_enabled:
                return
            Color(0.0, 1.0, 0.35, 0.05)
            h = int(self.height)
            w = int(self.width)
            for y in range(0, h, 14):
                self.scanline_rects.append(Rectangle(pos=(0, y), size=(w, 2)))

    def _rebuild_hud_brackets(self):
        with self.canvas:
            for ln in self.hud_lines:
                self.canvas.remove(ln)
            self.hud_lines.clear()
            if not self.hud_brackets_enabled:
                return
            w = float(self.width)
            h = float(self.height)
            pad = 10.0
            arm = 24.0
            self.hud_color.rgba = (0.0, 1.0, 0.35, 0.55)
            corners = [
                [(pad, h - pad - arm), (pad, h - pad), (pad + arm, h - pad)],
                [(w - pad - arm, h - pad), (w - pad, h - pad), (w - pad, h - pad - arm)],
                [(pad, pad + arm), (pad, pad), (pad + arm, pad)],
                [(w - pad - arm, pad), (w - pad, pad), (w - pad, pad + arm)],
            ]
            for pts in corners:
                self.hud_lines.append(Line(points=pts, width=1.4))

    def _init_matrix(self):
        w = max(1, int(self.width))
        h = max(1, int(self.height))
        self.cols = max(1, w // self.font_size)
        max_rows = max(1, h // self.font_size)
        self.drops = [random.randint(0, max_rows) for _ in range(self.cols)]

    def log(self, msg, level="INFO"):
        ts = time.strftime("%H:%M:%S")
        entry = (level, f"[{ts}][{level}] {msg}")
        self.log_entries.append(entry)
        Clock.schedule_once(lambda *_: self._refresh_log_label(), 0)

    def _refresh_log_label(self):
        if self.log_filter == "ALL":
            filtered = [txt for _, txt in self.log_entries]
        else:
            filtered = [txt for lvl, txt in self.log_entries if lvl == self.log_filter or lvl == "OK"]
        shown = filtered[-self.visible_log_count :]
        self.log_label.text = "\n".join(shown)

    def cycle_log_filter(self):
        order = ["ALL", "OK", "WARN", "SCAN"]
        idx = (order.index(self.log_filter) + 1) % len(order)
        self.log_filter = order[idx]
        self._refresh_log_label()
        self.log(f"Log filtresi: {self.log_filter}", level="INFO")

    def sync_status_labels(self):
        Clock.schedule_once(lambda *_: self._apply_status_labels(), 0)

    def _apply_status_labels(self):
        c = self.controller
        if c.nearest_host:
            nh = c.nearest_host
            self.nearest_label.text = f"EN YAKIN: {nh['ip']} ({nh['latency']:.1f}ms) | {c.subnet_prefix}.0/24"
        else:
            pct = int(c.progress * 100) if c.scanning else 0
            state = f"TARANIYOR %{pct}" if c.scanning else "BEKLEMEDE"
            self.nearest_label.text = f"EN YAKIN: -- | {c.subnet_prefix}.0/24 ({state})"

        avg_str = f"{c.avg_latency_ms:.1f}ms" if c.avg_latency_ms is not None else "--"
        self.stats_label.text = f"AKTIF: {len(c.active_hosts)} | AVG: {avg_str} | FPS: {self.fps_estimate:.0f}"

    def _copy_and_save_report(self):
        path = self.controller.export_report()
        lines = [txt for _, txt in list(self.log_entries)[-20:]]
        try:
            Clipboard.copy("\n".join(lines))
            self.log("Son 20 log panoya kopyalandi.", level="OK")
        except Exception:
            pass
        if path:
            self.log(f"JSON rapor yolu: {path}", level="INFO")

    # --- Dokunmatik çizim işlemleri ---
    def on_touch_down(self, touch):
        if super().on_touch_down(touch):
            return True
        if not self.drawing_enabled:
            return False
        # Alt buton alanına dokunulurken çizim başlatma
        if touch.y < self.height * 0.17:
            return False
        _, rgba = DRAW_COLORS[self.draw_color_idx]
        with self.canvas:
            Color(*rgba)
            self.current_line = Line(points=[touch.x, touch.y], width=self.draw_width)
            self.draw_lines.append(self.current_line)
        return True

    def on_touch_move(self, touch):
        if self.current_line is not None:
            self.current_line.points += [touch.x, touch.y]
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        self.current_line = None
        return super().on_touch_up(touch)

    def clear_drawings(self):
        for ln in self.draw_lines:
            try:
                self.canvas.remove(ln)
            except Exception:
                pass
        self.draw_lines.clear()
        self.current_line = None
        self.log("Cizim katmani temizlendi.", level="INFO")

    def undo_last_line(self):
        if not self.draw_lines:
            self.log("Geri alinacak cizgi yok.", level="WARN")
            return
        last = self.draw_lines.pop()
        try:
            self.canvas.remove(last)
        except Exception:
            pass
        self.log("Son cizgi geri alindi.", level="INFO")

    def cycle_draw_color(self):
        self.draw_color_idx = (self.draw_color_idx + 1) % len(DRAW_COLORS)
        name, _ = DRAW_COLORS[self.draw_color_idx]
        self.log(f"Cizim rengi: {name}", level="INFO")

    def cycle_matrix_mode(self):
        # Karakter seti ve aktiflik arasında geçiş yapar
        if not self.matrix_enabled:
            self.matrix_enabled = True
            self.charset_idx = 0
        else:
            if self.charset_idx + 1 < len(self.charset_keys):
                self.charset_idx += 1
            else:
                self.matrix_enabled = False
        key = self.charset_keys[self.charset_idx]
        state = f"ACIK ({key})" if self.matrix_enabled else "KAPALI"
        self.log(f"Matrix yagmuru: {state}", level="INFO")

    def _periodic_maintenance(self, dt):
        self.controller.refresh_network_identity()
        if self.controller.auto_rescan and not self.controller.scanning:
            self.controller.start_scan()

    def _tick_ui(self, dt):
        # FPS hesaplama
        self._fps_frames += 1
        now = time.monotonic()
        elapsed = now - self._fps_last_t
        if elapsed >= 0.8:
            self.fps_estimate = self._fps_frames / elapsed
            self._fps_frames = 0
            self._fps_last_t = now
            self._apply_status_labels()

        # Eski Matrix karakter label'larını temizle
        for lbl in self.matrix_labels:
            try:
                self.remove_widget(lbl)
            except Exception:
                pass
        self.matrix_labels.clear()

        if not self.matrix_enabled or self.cols <= 0:
            return

        h = max(1, int(self.height))
        rows = max(1, h // self.font_size)
        charset = MATRIX_CHARSETS[self.charset_keys[self.charset_idx]]

        for col in range(self.cols):
            row = int(self.drops[col])
            x = col * self.font_size
            y = h - (row * self.font_size)

            # Sağ üst log ve alt buton alanlarında yoğun kalabalığı azalt
            if 0 <= y <= h and not (x > self.width * 0.52 and y > self.height * 0.52):
                lbl = Label(
                    text=random.choice(charset),
                    font_size=f"{max(10, self.font_size - 5)}sp",
                    color=(0.0, 1.0, 0.35, self.matrix_alpha),
                    size_hint=(None, None),
                    size=(self.font_size, self.font_size),
                    pos=(x, y),
                )
                self.add_widget(lbl)
                self.matrix_labels.append(lbl)

            self.drops[col] += self.drop_speed
            if self.drops[col] > rows and random.random() > 0.96:
                self.drops[col] = 0.0


class GhostShellApp(App):
    def build(self):
        Window.clearcolor = (0.0, 0.0, 0.0, 1.0)
        self.root_hud = GhostShellHUD()
        if kivy_platform == "android":
            Clock.schedule_once(lambda _dt: self.request_camera_permission(), 0)
        else:
            self.root_hud.enable_camera()
        return self.root_hud

    def request_camera_permission(self):
        if kivy_platform != "android":
            self.root_hud.enable_camera()
            return

        try:
            from android.permissions import Permission, check_permission, request_permissions

            if check_permission(Permission.CAMERA):
                self.root_hud.enable_camera()
                return
            request_permissions([Permission.CAMERA], self._on_camera_permission)
        except Exception as exc:
            self.root_hud.log(f"Kamera izni istenemedi: {exc}", level="WARN")

    def _on_camera_permission(self, _permissions, grants):
        if grants and all(grants):
            Clock.schedule_once(lambda _dt: self.root_hud.enable_camera(), 0)
        else:
            self.root_hud.log("Kamera izni verilmedi; onizleme kapali.", level="WARN")

    def on_stop(self):
        try:
            self.root_hud.controller.stop_scan()
        except Exception:
            pass
        try:
            if getattr(self.root_hud, "camera_widget", None) is not None:
                self.root_hud.camera_widget.play = False
        except Exception:
            pass


if __name__ == "__main__":
    GhostShellApp().run()
