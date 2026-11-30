
import tkinter as tk
from tkinter import filedialog, messagebox
import psutil
import platform
import subprocess
import threading
import urllib.request
import json
import datetime
import re
import os
from collections import deque


# =========================================================
# NOVAPC DIAGNOSTICS 4.0
# =========================================================

APP_NAME = "NovaPC Diagnostics 4.0"
SENSOR_URL = "http://localhost:8085/data.json"

BG = "#0b1118"
SIDEBAR = "#101923"
PANEL = "#17232f"
PANEL2 = "#1e2d3b"
GREEN = "#00e676"
RED = "#ff5252"
ORANGE = "#ffab40"
WHITE = "#f3f6f9"
GREY = "#91a0af"
BORDER = "#2b3c4c"

FONT = ("Segoe UI", 10)
BOLD = ("Segoe UI", 10, "bold")
SMALL = ("Segoe UI", 9)
TITLE = ("Segoe UI", 23, "bold")
VALUE = ("Segoe UI", 25, "bold")


# =========================================================
# GENERAL HELPERS
# =========================================================

def run_powershell(command):
    try:
        result = subprocess.run(
            [
                "powershell", "-NoProfile",
                "-ExecutionPolicy", "Bypass",
                "-Command", command
            ],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.stdout.strip() or "Unavailable"
    except Exception:
        return "Unavailable"


def parse_number(value):
    if value is None:
        return None

    match = re.search(r"-?\d+(?:\.\d+)?", str(value))

    if not match:
        return None

    try:
        return float(match.group())
    except ValueError:
        return None


def get_cpu_name():
    return run_powershell(
        "(Get-CimInstance Win32_Processor).Name"
    )


def get_gpu_name():
    return run_powershell(
        "(Get-CimInstance Win32_VideoController | "
        "Select-Object -First 1).Name"
    )


def get_motherboard():
    return run_powershell(
        "(Get-CimInstance Win32_BaseBoard | "
        "ForEach-Object { $_.Manufacturer + ' ' + $_.Product })"
    )


# =========================================================
# LIBRE HARDWARE MONITOR
# =========================================================

def get_lhm_data():
    try:
        request = urllib.request.Request(
            SENSOR_URL,
            headers={"User-Agent": "NovaPC-Diagnostics"}
        )

        with urllib.request.urlopen(request, timeout=3) as response:
            return json.loads(
                response.read().decode("utf-8")
            )

    except Exception:
        return None


def find_category(node, category_name):
    if not isinstance(node, dict):
        return None

    for child in node.get("Children", []):
        if child.get("Text", "").strip().lower() == category_name.lower():
            return child

    return None


def find_sensor(node, sensor_name):
    if not isinstance(node, dict):
        return None

    for child in node.get("Children", []):
        if child.get("Text", "").strip().lower() == sensor_name.lower():
            return parse_number(child.get("Value"))

    return None


def get_drive_data(drive_node):
    result = {
        "temperature": None,
        "life": None
    }

    temperature_category = find_category(
        drive_node, "Temperatures"
    )

    levels_category = find_category(
        drive_node, "Levels"
    )

    if temperature_category:
        result["temperature"] = find_sensor(
            temperature_category, "Composite Temperature"
        )

    if levels_category:
        result["life"] = find_sensor(
            levels_category, "Life"
        )

    return result


def get_sensor_data():
    data = get_lhm_data()

    result = {
        "online": False,

        "cpu_temp": None,
        "cpu_load": None,
        "cpu_clock": None,
        "cpu_power": None,

        "gpu_temp": None,
        "gpu_hotspot": None,
        "gpu_memory_temp": None,
        "gpu_load": None,
        "gpu_clock": None,
        "gpu_power": None,
        "gpu_fan": None,
        "gpu_memory_used": None,

        "drives": {}
    }

    if not data:
        return result

    result["online"] = True

    def walk(node):
        if not isinstance(node, dict):
            return

        name = node.get("Text", "").lower()
        hardware_id = node.get("HardwareId", "").lower()

        # CPU
        if (
            hardware_id.startswith("/amdcpu")
            or "ryzen 7 5800x3d" in name
        ):
            temp = find_category(node, "Temperatures")
            load = find_category(node, "Load")
            clocks = find_category(node, "Clocks")
            powers = find_category(node, "Powers")

            if temp:
                result["cpu_temp"] = find_sensor(
                    temp, "Core (Tctl/Tdie)"
                )

            if load:
                result["cpu_load"] = find_sensor(
                    load, "CPU Total"
                )

            if clocks:
                result["cpu_clock"] = find_sensor(
                    clocks, "Cores (Average)"
                )

            if powers:
                result["cpu_power"] = find_sensor(
                    powers, "Package"
                )

        # GPU
        if (
            hardware_id.startswith("/gpu-amd")
            or "radeon rx 9070" in name
        ):
            temp = find_category(node, "Temperatures")
            load = find_category(node, "Load")
            clocks = find_category(node, "Clocks")
            powers = find_category(node, "Powers")
            fans = find_category(node, "Fans")
            data_category = find_category(node, "Data")

            if temp:
                result["gpu_temp"] = find_sensor(
                    temp, "GPU Core"
                )
                result["gpu_hotspot"] = find_sensor(
                    temp, "GPU Hot Spot"
                )
                result["gpu_memory_temp"] = find_sensor(
                    temp, "GPU Memory"
                )

            if load:
                result["gpu_load"] = find_sensor(
                    load, "GPU Core"
                )

            if clocks:
                result["gpu_clock"] = find_sensor(
                    clocks, "GPU Core"
                )

            if powers:
                result["gpu_power"] = find_sensor(
                    powers, "GPU Package"
                )

            if fans:
                result["gpu_fan"] = find_sensor(
                    fans, "GPU Fan"
                )

            if data_category:
                result["gpu_memory_used"] = find_sensor(
                    data_category, "GPU Memory Used"
                )

        # SSDs
        if "samsung ssd 970 evo plus 1tb" in name:
            result["drives"]["Samsung SSD 970 EVO Plus 1TB"] = (
                get_drive_data(node)
            )

        if "ct1000p3ssd8" in name or "crucial p3" in name:
            result["drives"]["Crucial P3 1TB"] = (
                get_drive_data(node)
            )

        for child in node.get("Children", []):
            walk(child)

    walk(data)

    return result


# =========================================================
# SMART DIAGNOSTICS
# =========================================================

def check_temperature(name, value, warning, critical):
    if value is None:
        return "UNAVAILABLE", f"{name}: sensor unavailable"

    if value >= critical:
        return "CRITICAL", f"{name}: {value:.1f} °C"

    if value >= warning:
        return "WARNING", f"{name}: {value:.1f} °C"

    return "OK", f"{name}: {value:.1f} °C"


def check_health(name, value):
    if value is None:
        return "UNAVAILABLE", f"{name}: health unavailable"

    if value <= 10:
        return "CRITICAL", f"{name}: {value:.0f}% health"

    if value <= 25:
        return "WARNING", f"{name}: {value:.0f}% health"

    return "OK", f"{name}: {value:.0f}% health"


def run_smart_diagnostics(sensors):
    checks = []

    checks.append(
        check_temperature(
            "CPU", sensors["cpu_temp"], 80, 90
        )
    )

    checks.append(
        check_temperature(
            "GPU", sensors["gpu_temp"], 80, 90
        )
    )

    checks.append(
        check_temperature(
            "GPU Hot Spot", sensors["gpu_hotspot"], 95, 105
        )
    )

    for name in [
        "Samsung SSD 970 EVO Plus 1TB",
        "Crucial P3 1TB"
    ]:
        drive = sensors["drives"].get(name)

        if drive is None:
            checks.append(
                ("UNAVAILABLE", f"{name}: not detected")
            )
            continue

        checks.append(
            check_temperature(
                name, drive["temperature"], 55, 70
            )
        )

        checks.append(
            check_health(name, drive["life"])
        )

    return checks


# =========================================================
# NOVAPC APPLICATION
# =========================================================

class NovaPC:

    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1250x820")
        self.root.minsize(1050, 700)
        self.root.configure(bg=BG)

        self.sensors = {}
        self.scan_text = ""
        self.current_page = "Dashboard"
        self.scan_running = False

        self.cpu_history = deque(maxlen=60)
        self.gpu_history = deque(maxlen=60)

        self.create_layout()
        self.show_page("Dashboard")

        # Start monitoring
        psutil.cpu_percent(interval=None)
        self.update_live_data()

    # =====================================================
    # MAIN LAYOUT
    # =====================================================

    def create_layout(self):
        self.sidebar = tk.Frame(
            self.root,
            bg=SIDEBAR,
            width=220
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.content = tk.Frame(
            self.root,
            bg=BG
        )
        self.content.pack(
            side="right",
            fill="both",
            expand=True
        )

        # Sidebar logo
        logo = tk.Frame(self.sidebar, bg=SIDEBAR)
        logo.pack(fill="x", padx=20, pady=(28, 35))

        tk.Label(
            logo,
            text="NOVAPC",
            bg=SIDEBAR,
            fg=GREEN,
            font=("Segoe UI", 22, "bold")
        ).pack(anchor="w")

        tk.Label(
            logo,
            text="DIAGNOSTICS 4.0",
            bg=SIDEBAR,
            fg=GREY,
            font=("Segoe UI", 8, "bold")
        ).pack(anchor="w")

        tk.Frame(
            self.sidebar,
            bg=BORDER,
            height=1
        ).pack(fill="x", padx=15, pady=(0, 20))

        self.nav_buttons = {}

        for page, icon in [
            ("Dashboard", "⌂"),
            ("Monitoring", "◉"),
            ("Diagnostics", "✓"),
            ("Reports", "▤"),
            ("Settings", "⚙")
        ]:
            button = tk.Button(
                self.sidebar,
                text=f"  {icon}   {page}",
                command=lambda p=page: self.show_page(p),
                anchor="w",
                bg=SIDEBAR,
                fg=GREY,
                activebackground=PANEL2,
                activeforeground=GREEN,
                relief="flat",
                bd=0,
                font=BOLD,
                padx=20,
                pady=15,
                cursor="hand2"
            )
            button.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[page] = button

        # Sidebar bottom status
        bottom = tk.Frame(self.sidebar, bg=SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=20, pady=25)

        tk.Frame(
            bottom, bg=BORDER, height=1
        ).pack(fill="x", pady=(0, 15))

        tk.Label(
            bottom,
            text="SYSTEM STATUS",
            bg=SIDEBAR,
            fg=GREY,
            font=("Segoe UI", 8, "bold")
        ).pack(anchor="w")

        self.sidebar_status = tk.Label(
            bottom,
            text="● CONNECTING",
            bg=SIDEBAR,
            fg=ORANGE,
            font=BOLD
        )
        self.sidebar_status.pack(anchor="w", pady=6)

        tk.Label(
            bottom,
            text="NovaPC Diagnostics 4.0",
            bg=SIDEBAR,
            fg=GREY,
            font=("Segoe UI", 8)
        ).pack(anchor="w", pady=(10, 0))

    # =====================================================
    # PAGE HEADER
    # =====================================================

    def page_header(self, title, subtitle):
        header = tk.Frame(self.content, bg=BG)
        header.pack(fill="x", padx=30, pady=(25, 15))

        left = tk.Frame(header, bg=BG)
        left.pack(side="left")

        tk.Label(
            left,
            text=title,
            bg=BG,
            fg=WHITE,
            font=TITLE
        ).pack(anchor="w")

        tk.Label(
            left,
            text=subtitle,
            bg=BG,
            fg=GREY,
            font=SMALL
        ).pack(anchor="w", pady=(4, 0))

        self.clock_label = tk.Label(
            header,
            text="",
            bg=BG,
            fg=GREY,
            font=SMALL
        )
        self.clock_label.pack(side="right", pady=10)

        self.update_clock()

    def update_clock(self):
        if not self.root.winfo_exists():
            return

        self.clock_label.config(
            text=datetime.datetime.now().strftime(
                "%d.%m.%Y  |  %H:%M:%S"
            )
        )

        self.root.after(1000, self.update_clock)

    # =====================================================
    # PAGE NAVIGATION
    # =====================================================

    def show_page(self, page):
        self.current_page = page

        for name, button in self.nav_buttons.items():
            if name == page:
                button.config(
                    bg=PANEL2,
                    fg=GREEN
                )
            else:
                button.config(
                    bg=SIDEBAR,
                    fg=GREY
                )

        for widget in self.content.winfo_children():
            widget.destroy()

        if page == "Dashboard":
            self.create_dashboard()

        elif page == "Monitoring":
            self.create_monitoring()

        elif page == "Diagnostics":
            self.create_diagnostics()

        elif page == "Reports":
            self.create_reports()

        elif page == "Settings":
            self.create_settings()

    # =====================================================
    # UI COMPONENTS
    # =====================================================

    def create_card(self, parent, title, subtitle=""):
        card = tk.Frame(
            parent,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=18,
            pady=16
        )

        tk.Label(
            card,
            text=title.upper(),
            bg=PANEL,
            fg=GREY,
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")

        value = tk.Label(
            card,
            text="--",
            bg=PANEL,
            fg=GREEN,
            font=VALUE
        )
        value.pack(anchor="w", pady=(10, 2))

        detail = tk.Label(
            card,
            text=subtitle,
            bg=PANEL,
            fg=GREY,
            font=SMALL
        )
        detail.pack(anchor="w")

        return card, value, detail

    def create_section_title(self, parent, title):
        tk.Label(
            parent,
            text=title.upper(),
            bg=BG,
            fg=WHITE,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=(15, 10))

    def create_action_button(self, parent, text, command, primary=False):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=GREEN if primary else PANEL2,
            fg=BG if primary else WHITE,
            activebackground=GREEN,
            activeforeground=BG,
            relief="flat",
            bd=0,
            font=BOLD,
            padx=18,
            pady=11,
            cursor="hand2"
        )

    # =====================================================
    # DASHBOARD
    # =====================================================

    def create_dashboard(self):
        self.page_header(
            "Dashboard",
            "Real-time overview of your PC hardware"
        )

        body = tk.Frame(self.content, bg=BG)
        body.pack(fill="both", expand=True, padx=25, pady=5)

        # First row
        row1 = tk.Frame(body, bg=BG)
        row1.pack(fill="x")

        self.cpu_load_card, self.cpu_load_value, self.cpu_load_detail = (
            self.create_card(row1, "CPU LOAD", "Processor utilization")
        )
        self.cpu_load_card.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.ram_card, self.ram_value, self.ram_detail = (
            self.create_card(row1, "RAM USAGE", "System memory")
        )
        self.ram_card.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.disk_card, self.disk_value, self.disk_detail = (
            self.create_card(row1, "DISK C:", "System drive")
        )
        self.disk_card.pack(
            side="left", fill="both", expand=True, padx=5
        )

        # Second row
        row2 = tk.Frame(body, bg=BG)
        row2.pack(fill="x", pady=12)

        self.cpu_temp_card, self.cpu_temp_value, self.cpu_temp_detail = (
            self.create_card(row2, "CPU TEMPERATURE", "Ryzen processor")
        )
        self.cpu_temp_card.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.gpu_temp_card, self.gpu_temp_value, self.gpu_temp_detail = (
            self.create_card(row2, "GPU TEMPERATURE", "Radeon graphics")
        )
        self.gpu_temp_card.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.gpu_load_card, self.gpu_load_value, self.gpu_load_detail = (
            self.create_card(row2, "GPU LOAD", "Graphics utilization")
        )
        self.gpu_load_card.pack(
            side="left", fill="both", expand=True, padx=5
        )

        # Hardware information
        self.create_section_title(body, "Hardware monitoring")

        hardware = tk.Frame(
            body,
            bg=PANEL,
            padx=18,
            pady=15,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        hardware.pack(fill="x", padx=5)

        self.hardware_labels = {}

        for key, title in [
            ("cpu", "CPU"),
            ("gpu", "GPU"),
            ("samsung", "SAMSUNG SSD"),
            ("crucial", "CRUCIAL SSD")
        ]:
            line = tk.Frame(hardware, bg=PANEL)
            line.pack(fill="x", pady=5)

            tk.Label(
                line,
                text=title,
                bg=PANEL,
                fg=GREY,
                font=BOLD,
                width=17,
                anchor="w"
            ).pack(side="left")

            label = tk.Label(
                line,
                text="Waiting for sensor data...",
                bg=PANEL,
                fg=WHITE,
                font=FONT,
                anchor="w"
            )
            label.pack(side="left")

            self.hardware_labels[key] = label

        # Actions
        actions = tk.Frame(body, bg=BG)
        actions.pack(fill="x", padx=5, pady=18)

        self.create_action_button(
            actions, "SCAN SYSTEM", self.start_scan, True
        ).pack(side="left", padx=(0, 10))

        self.create_action_button(
            actions, "SMART DIAGNOSTICS",
            lambda: self.show_page("Diagnostics")
        ).pack(side="left", padx=5)

    # =====================================================
    # MONITORING PAGE
    # =====================================================

    def create_monitoring(self):
        self.page_header(
            "Monitoring",
            "Live hardware sensors and temperature history"
        )

        body = tk.Frame(self.content, bg=BG)
        body.pack(fill="both", expand=True, padx=30, pady=5)

        cards = tk.Frame(body, bg=BG)
        cards.pack(fill="x")

        self.monitor_cpu, self.monitor_cpu_value, self.monitor_cpu_detail = (
            self.create_card(cards, "CPU TEMP")
        )
        self.monitor_cpu.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.monitor_gpu, self.monitor_gpu_value, self.monitor_gpu_detail = (
            self.create_card(cards, "GPU TEMP")
        )
        self.monitor_gpu.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.monitor_hotspot, self.monitor_hotspot_value, self.monitor_hotspot_detail = (
            self.create_card(cards, "GPU HOT SPOT")
        )
        self.monitor_hotspot.pack(
            side="left", fill="both", expand=True, padx=5
        )

        self.create_section_title(body, "Temperature history")

        graph_panel = tk.Frame(
            body,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=12,
            pady=12
        )
        graph_panel.pack(fill="both", expand=True, padx=5)

        self.graph = tk.Canvas(
            graph_panel,
            bg="#101923",
            highlightthickness=0,
            height=300
        )
        self.graph.pack(fill="both", expand=True)

        self.graph.bind(
            "<Configure>",
            lambda event: self.draw_graph()
        )

        self.create_section_title(body, "Additional GPU sensors")

        self.gpu_info_label = tk.Label(
            body,
            text="Waiting for sensor data...",
            bg=BG,
            fg=GREY,
            font=FONT,
            justify="left"
        )
        self.gpu_info_label.pack(anchor="w", padx=8)

    def draw_graph(self):
        if not hasattr(self, "graph"):
            return

        canvas = self.graph
        canvas.delete("all")

        width = canvas.winfo_width()
        height = canvas.winfo_height()

        if width < 100 or height < 100:
            return

        left = 45
        right = width - 20
        top = 20
        bottom = height - 35

        # Grid
        for temp in range(0, 101, 20):
            y = bottom - (temp / 100) * (bottom - top)

            canvas.create_line(
                left, y, right, y,
                fill=BORDER,
                dash=(3, 5)
            )

            canvas.create_text(
                25, y,
                text=str(temp),
                fill=GREY,
                font=("Segoe UI", 8)
            )

        canvas.create_text(
            left, height - 12,
            text="OLDER",
            fill=GREY,
            font=("Segoe UI", 8),
            anchor="w"
        )

        canvas.create_text(
            right, height - 12,
            text="NOW",
            fill=GREY,
            font=("Segoe UI", 8),
            anchor="e"
        )

        self.draw_graph_line(
            self.cpu_history,
            GREEN,
            left, right, top, bottom
        )

        self.draw_graph_line(
            self.gpu_history,
            "#42a5f5",
            left, right, top, bottom
        )

        canvas.create_text(
            width - 150, 12,
            text="CPU  ━",
            fill=GREEN,
            font=BOLD
        )

        canvas.create_text(
            width - 70, 12,
            text="GPU  ━",
            fill="#42a5f5",
            font=BOLD
        )

    def draw_graph_line(self, history, color, left, right, top, bottom):
        if len(history) < 2:
            return

        points = []

        for index, value in enumerate(history):
            x = left + (
                index / max(len(history) - 1, 1)
            ) * (right - left)

            value = max(0, min(100, value))

            y = bottom - (
                value / 100
            ) * (bottom - top)

            points.extend([x, y])

        self.graph.create_line(
            *points,
            fill=color,
            width=2,
            smooth=True
        )

    # =====================================================
    # DIAGNOSTICS PAGE
    # =====================================================

    def create_diagnostics(self):
        self.page_header(
            "Smart Diagnostics",
            "Automatic hardware health and temperature checks"
        )

        body = tk.Frame(self.content, bg=BG)
        body.pack(fill="both", expand=True, padx=30, pady=5)

        actions = tk.Frame(body, bg=BG)
        actions.pack(fill="x", pady=10)

        self.create_action_button(
            actions, "RUN DIAGNOSTICS",
            self.show_smart, True
        ).pack(side="left")

        self.diagnostic_summary = tk.Label(
            body,
            text="Run a diagnostic check to inspect your hardware.",
            bg=BG,
            fg=GREY,
            font=FONT
        )
        self.diagnostic_summary.pack(anchor="w", pady=12)

        panel = tk.Frame(
            body,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        panel.pack(fill="both", expand=True)

        self.diagnostic_output = tk.Text(
            panel,
            bg=PANEL,
            fg=WHITE,
            insertbackground=GREEN,
            font=("Consolas", 10),
            relief="flat",
            wrap="word",
            padx=18,
            pady=18
        )
        self.diagnostic_output.pack(
            fill="both", expand=True, padx=5, pady=5
        )

        self.diagnostic_output.insert(
            "end",
            "NOVAPC SMART DIAGNOSTICS\n"
            "========================================\n\n"
            "Press RUN DIAGNOSTICS to start the check.\n"
        )

    def show_smart(self):
        sensors = get_sensor_data()
        self.sensors = sensors

        if not sensors["online"]:
            messagebox.showwarning(
                APP_NAME,
                "LibreHardwareMonitor is offline.\n\n"
                "Open LibreHardwareMonitor and enable:\n"
                "Options -> Remote Web Server -> Run"
            )
            return

        checks = run_smart_diagnostics(sensors)

        lines = [
            "NOVAPC SMART DIAGNOSTICS",
            "=" * 50,
            datetime.datetime.now().strftime(
                "Date: %d.%m.%Y %H:%M:%S"
            ),
            ""
        ]

        for status, description in checks:
            lines.append(f"[{status}]  {description}")

        lines.extend([
            "",
            "=" * 50,
            "DIAGNOSTIC CHECK COMPLETED"
        ])

        report = "\n".join(lines)

        if hasattr(self, "diagnostic_output"):
            self.diagnostic_output.delete("1.0", "end")
            self.diagnostic_output.insert("end", report)

        self.scan_text = report

        critical = sum(
            1 for status, _ in checks if status == "CRITICAL"
        )
        warning = sum(
            1 for status, _ in checks if status == "WARNING"
        )
        unavailable = sum(
            1 for status, _ in checks if status == "UNAVAILABLE"
        )

        if critical:
            color = RED
            summary = f"{critical} critical issue(s) detected."
        elif warning:
            color = ORANGE
            summary = f"{warning} warning(s) detected."
        elif unavailable:
            color = GREY
            summary = f"{unavailable} sensor(s) unavailable."
        else:
            color = GREEN
            summary = "All available checks passed."

        self.diagnostic_summary.config(
            text=summary,
            fg=color
        )

    # =====================================================
    # REPORTS PAGE
    # =====================================================

    def create_reports(self):
        self.page_header(
            "Reports",
            "Generate, view and export system reports"
        )

        body = tk.Frame(self.content, bg=BG)
        body.pack(fill="both", expand=True, padx=30, pady=5)

        panel = tk.Frame(
            body,
            bg=PANEL,
            padx=20,
            pady=20,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        panel.pack(fill="x", pady=10)

        tk.Label(
            panel,
            text="SYSTEM REPORT",
            bg=PANEL,
            fg=WHITE,
            font=("Segoe UI", 13, "bold")
        ).pack(anchor="w")

        tk.Label(
            panel,
            text="Scan your PC and export a detailed hardware report.",
            bg=PANEL,
            fg=GREY,
            font=FONT
        ).pack(anchor="w", pady=8)

        buttons = tk.Frame(panel, bg=PANEL)
        buttons.pack(anchor="w", pady=10)

        self.create_action_button(
            buttons, "GENERATE REPORT",
            self.start_scan, True
        ).pack(side="left", padx=(0, 10))

        self.create_action_button(
            buttons, "EXPORT REPORT",
            self.export_report
        ).pack(side="left")

        self.create_section_title(body, "Latest report")

        report_panel = tk.Frame(
            body,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        report_panel.pack(fill="both", expand=True)

        self.report_output = tk.Text(
            report_panel,
            bg="#101923",
            fg=WHITE,
            font=("Consolas", 9),
            relief="flat",
            wrap="word",
            padx=15,
            pady=15
        )
        self.report_output.pack(
            fill="both", expand=True, padx=5, pady=5
        )

        self.report_output.insert(
            "end",
            "No report generated yet.\n"
        )

    # =====================================================
    # SETTINGS PAGE
    # =====================================================

    def create_settings(self):
        self.page_header(
            "Settings",
            "Application information and sensor configuration"
        )

        body = tk.Frame(self.content, bg=BG)
        body.pack(fill="both", expand=True, padx=30, pady=5)

        panel = tk.Frame(
            body,
            bg=PANEL,
            padx=22,
            pady=22,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        panel.pack(fill="x", pady=10)

        settings = [
            ("Application", APP_NAME),
            ("Sensor provider", "LibreHardwareMonitor"),
            ("Sensor endpoint", SENSOR_URL),
            ("Refresh interval", "2 seconds"),
            ("Operating system", "Windows 10 / Windows 11"),
            ("Interface", "Dark Gaming Dashboard"),
            ("Version", "4.0")
        ]

        for name, value in settings:
            line = tk.Frame(panel, bg=PANEL)
            line.pack(fill="x", pady=8)

            tk.Label(
                line,
                text=name,
                bg=PANEL,
                fg=GREY,
                font=BOLD,
                width=20,
                anchor="w"
            ).pack(side="left")

            tk.Label(
                line,
                text=value,
                bg=PANEL,
                fg=WHITE,
                font=FONT,
                anchor="w"
            ).pack(side="left")

        self.create_section_title(body, "LibreHardwareMonitor")

        tk.Label(
            body,
            text=(
                "To receive live hardware data, LibreHardwareMonitor "
                "must be running with Remote Web Server enabled.\n\n"
                "Open LibreHardwareMonitor -> Options -> Remote Web "
                "Server -> Run."
            ),
            bg=BG,
            fg=GREY,
            font=FONT,
            justify="left"
        ).pack(anchor="w", padx=5)

    # =====================================================
    # LIVE MONITORING
    # =====================================================

    def update_live_data(self):
        try:
            cpu = psutil.cpu_percent(interval=None)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage("C:\\")

            if self.current_page == "Dashboard":
                self.cpu_load_value.config(text=f"{cpu:.1f}%")
                self.ram_value.config(text=f"{memory.percent:.1f}%")
                self.disk_value.config(text=f"{disk.percent:.1f}%")

                self.ram_detail.config(
                    text=f"{memory.used / (1024 ** 3):.1f} GB used"
                )

                self.disk_detail.config(
                    text=f"{disk.free / (1024 ** 3):.1f} GB free"
                )

        except Exception:
            pass

        sensors = get_sensor_data()
        self.sensors = sensors

        if sensors["online"]:
            self.sidebar_status.config(
                text="● SENSORS ONLINE",
                fg=GREEN
            )
        else:
            self.sidebar_status.config(
                text="● SENSORS OFFLINE",
                fg=RED
            )

        if sensors["online"]:
            cpu_temp = sensors["cpu_temp"]
            gpu_temp = sensors["gpu_temp"]
            hotspot = sensors["gpu_hotspot"]
            gpu_load = sensors["gpu_load"]

            if cpu_temp is not None:
                self.cpu_history.append(cpu_temp)

            if gpu_temp is not None:
                self.gpu_history.append(gpu_temp)

            if self.current_page == "Dashboard":
                self.cpu_temp_value.config(
                    text=self.format_value(cpu_temp, "°C")
                )
                self.gpu_temp_value.config(
                    text=self.format_value(gpu_temp, "°C")
                )
                self.gpu_load_value.config(
                    text=self.format_value(gpu_load, "%")
                )

                self.hardware_labels["cpu"].config(
                    text=self.format_value(cpu_temp, "°C")
                )
                self.hardware_labels["gpu"].config(
                    text=self.format_value(gpu_temp, "°C")
                )

                samsung = sensors["drives"].get(
                    "Samsung SSD 970 EVO Plus 1TB"
                )
                crucial = sensors["drives"].get("Crucial P3 1TB")

                self.hardware_labels["samsung"].config(
                    text=self.drive_summary(samsung)
                )
                self.hardware_labels["crucial"].config(
                    text=self.drive_summary(crucial)
                )

            elif self.current_page == "Monitoring":
                self.monitor_cpu_value.config(
                    text=self.format_value(cpu_temp, "°C")
                )
                self.monitor_gpu_value.config(
                    text=self.format_value(gpu_temp, "°C")
                )
                self.monitor_hotspot_value.config(
                    text=self.format_value(hotspot, "°C")
                )

                self.monitor_cpu_detail.config(
                    text=f"CPU load: {self.format_value(sensors['cpu_load'], '%')}"
                )
                self.monitor_gpu_detail.config(
                    text=f"GPU load: {self.format_value(gpu_load, '%')}"
                )
                self.monitor_hotspot_detail.config(
                    text="GPU Hot Spot temperature"
                )

                self.gpu_info_label.config(
                    text=(
                        f"GPU Memory Temperature: "
                        f"{self.format_value(sensors['gpu_memory_temp'], '°C')}\n"
                        f"GPU Clock: {self.format_value(sensors['gpu_clock'], 'MHz')}\n"
                        f"GPU Power: {self.format_value(sensors['gpu_power'], 'W')}\n"
                        f"GPU Fan: {self.format_value(sensors['gpu_fan'], 'RPM')}\n"
                        f"GPU Memory Used: "
                        f"{self.format_value(sensors['gpu_memory_used'], 'MB')}"
                    )
                )

                self.draw_graph()

        else:
            if self.current_page == "Dashboard":
                self.cpu_temp_value.config(text="OFFLINE")
                self.gpu_temp_value.config(text="OFFLINE")
                self.gpu_load_value.config(text="OFFLINE")

            elif self.current_page == "Monitoring":
                self.monitor_cpu_value.config(text="OFFLINE")
                self.monitor_gpu_value.config(text="OFFLINE")
                self.monitor_hotspot_value.config(text="OFFLINE")

        self.root.after(2000, self.update_live_data)

    @staticmethod
    def format_value(value, unit=""):
        if value is None:
            return "--"

        return f"{value:.1f} {unit}".strip()

    def drive_summary(self, drive):
        if not drive:
            return "Not detected"

        temp = self.format_value(drive["temperature"], "°C")
        life = self.format_value(drive["life"], "%")

        return f"{temp}  |  Health: {life}"

    # =====================================================
    # SYSTEM SCAN
    # =====================================================

    def start_scan(self):
        if self.scan_running:
            return

        self.scan_running = True

        if self.current_page == "Reports":
            self.report_output.delete("1.0", "end")
            self.report_output.insert(
                "end", "Scanning system...\nPlease wait."
            )

        threading.Thread(
            target=self.scan_system,
            daemon=True
        ).start()

    def scan_system(self):
        lines = []

        lines.extend([
            "=" * 60,
            "NOVAPC DIAGNOSTICS 4.0 - SYSTEM REPORT",
            "=" * 60,
            "",
            f"Date: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M:%S')}",
            f"Computer: {platform.node()}",
            f"Operating System: {platform.system()} {platform.release()}",
            "",
            "HARDWARE INFORMATION",
            "-" * 45,
            f"CPU: {get_cpu_name()}",
            f"GPU: {get_gpu_name()}",
            f"Motherboard: {get_motherboard()}"
        ])

        memory = psutil.virtual_memory()

        lines.append(
            f"RAM: {memory.total / (1024 ** 3):.1f} GB"
        )

        lines.extend([
            "",
            "STORAGE",
            "-" * 45
        ])

        for partition in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                lines.append(
                    f"{partition.device} "
                    f"({partition.mountpoint}) - "
                    f"{usage.percent:.1f}% used"
                )
            except Exception:
                continue

        sensors = get_sensor_data()

        lines.extend([
            "",
            "HARDWARE SENSORS",
            "-" * 45
        ])

        if sensors["online"]:
            sensor_items = [
                ("CPU Temperature", sensors["cpu_temp"], "°C"),
                ("CPU Load", sensors["cpu_load"], "%"),
                ("CPU Clock", sensors["cpu_clock"], "MHz"),
                ("CPU Power", sensors["cpu_power"], "W"),
                ("GPU Temperature", sensors["gpu_temp"], "°C"),
                ("GPU Hot Spot", sensors["gpu_hotspot"], "°C"),
                ("GPU Memory Temperature", sensors["gpu_memory_temp"], "°C"),
                ("GPU Load", sensors["gpu_load"], "%"),
                ("GPU Clock", sensors["gpu_clock"], "MHz"),
                ("GPU Power", sensors["gpu_power"], "W"),
                ("GPU Fan", sensors["gpu_fan"], "RPM"),
                ("GPU Memory Used", sensors["gpu_memory_used"], "MB")
            ]

            for name, value, unit in sensor_items:
                lines.append(
                    f"{name}: {self.format_value(value, unit)}"
                )

            lines.extend([
                "",
                "SSD INFORMATION",
                "-" * 45
            ])

            for name in [
                "Samsung SSD 970 EVO Plus 1TB",
                "Crucial P3 1TB"
            ]:
                drive = sensors["drives"].get(name)

                if drive:
                    lines.append(name)
                    lines.append(
                        "Temperature: "
                        + self.format_value(
                            drive["temperature"], "°C"
                        )
                    )
                    lines.append(
                        "Health: "
                        + self.format_value(drive["life"], "%")
                    )
                else:
                    lines.append(f"{name}: NOT DETECTED")

                lines.append("")

        else:
            lines.append("LibreHardwareMonitor: OFFLINE")

        lines.extend([
            "",
            "=" * 60,
            "SCAN COMPLETED"
        ])

        report = "\n".join(lines)

        self.root.after(
            0,
            lambda: self.finish_scan(report)
        )

    def finish_scan(self, report):
        self.scan_running = False
        self.scan_text = report

        if self.current_page == "Reports":
            self.report_output.delete("1.0", "end")
            self.report_output.insert("end", report)

    # =====================================================
    # EXPORT REPORT
    # =====================================================

    def export_report(self):
        content = self.scan_text.strip()

        if not content:
            if self.current_page == "Reports":
                content = self.report_output.get(
                    "1.0", "end"
                ).strip()

        if not content:
            messagebox.showwarning(
                APP_NAME,
                "Generate a report before exporting."
            )
            return

        filename = (
            "NovaPC_Report_"
            + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            + ".txt"
        )

        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=filename,
            filetypes=[
                ("Text files", "*.txt"),
                ("All files", "*.*")
            ]
        )

        if not path:
            return

        try:
            with open(path, "w", encoding="utf-8") as file:
                file.write(content)

            messagebox.showinfo(
                APP_NAME,
                f"Report saved successfully:\n{path}"
            )

        except Exception as error:
            messagebox.showerror(
                "Export Error",
                str(error)
            )


# =========================================================
# START APPLICATION
# =========================================================

if __name__ == "__main__":
    root = tk.Tk()
    app = NovaPC(root)
    root.mainloop()
