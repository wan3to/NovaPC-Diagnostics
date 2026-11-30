
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import psutil
import platform
import subprocess
import threading
import urllib.request
import json
import datetime
import re
import os


# ==========================================
# NOVAPC DIAGNOSTICS 3.3
# ==========================================

APP_NAME = "NovaPC Diagnostics 3.3"
SENSOR_URL = "http://localhost:8085/data.json"

BG = "#101820"
PANEL = "#1b2835"
PANEL2 = "#243444"
GREEN = "#00e676"
RED = "#ff5252"
ORANGE = "#ffab40"
WHITE = "#ffffff"
GREY = "#aab7c4"

FONT = ("Segoe UI", 10)
TITLE_FONT = ("Segoe UI", 19, "bold")


# ==========================================
# GENERAL HELPERS
# ==========================================

def run_powershell(command):
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                command
            ],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.stdout.strip()
    except Exception:
        return "Unavailable"


def parse_number(value):
    """Extracts the first numeric value from a sensor string."""
    if value is None:
        return None

    match = re.search(r"-?\d+(?:\.\d+)?", str(value))

    if not match:
        return None

    try:
        number = float(match.group())
        return number
    except ValueError:
        return None


def get_cpu_name():
    command = "(Get-CimInstance Win32_Processor).Name"
    result = run_powershell(command)
    return result or "Unavailable"


def get_gpu_name():
    command = "(Get-CimInstance Win32_VideoController | Select-Object -First 1).Name"
    result = run_powershell(command)
    return result or "Unavailable"


def get_motherboard():
    command = "(Get-CimInstance Win32_BaseBoard | ForEach-Object { $_.Manufacturer + ' ' + $_.Product })"
    result = run_powershell(command)
    return result or "Unavailable"


# ==========================================
# LIBRE HARDWARE MONITOR
# ==========================================

def get_lhm_data():
    try:
        request = urllib.request.Request(
            SENSOR_URL,
            headers={"User-Agent": "NovaPC-Diagnostics"}
        )

        with urllib.request.urlopen(request, timeout=3) as response:
            return json.loads(response.read().decode("utf-8"))

    except Exception:
        return None


def find_sensor(node, sensor_name):
    """Find a sensor by its exact name inside a category."""

    if not isinstance(node, dict):
        return None

    children = node.get("Children", [])

    for child in children:
        if child.get("Text", "").strip().lower() == sensor_name.lower():
            return parse_number(child.get("Value"))

    return None


def find_category(node, category_name):
    """Find a category such as Temperatures or Levels."""

    if not isinstance(node, dict):
        return None

    for child in node.get("Children", []):
        if child.get("Text", "").strip().lower() == category_name.lower():
            return child

    return None


def get_drive_data(drive_node):
    """
    Reads only:
    Temperatures -> Composite Temperature
    Levels -> Life
    """

    result = {
        "temperature": None,
        "life": None
    }

    temperature_category = find_category(
        drive_node,
        "Temperatures"
    )

    levels_category = find_category(
        drive_node,
        "Levels"
    )

    if temperature_category:
        result["temperature"] = find_sensor(
            temperature_category,
            "Composite Temperature"
        )

    if levels_category:
        result["life"] = find_sensor(
            levels_category,
            "Life"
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

    def walk(node, path=""):
        if not isinstance(node, dict):
            return

        name = node.get("Text", "")
        current_path = path + "/" + name.lower()

        hardware_id = node.get("HardwareId", "").lower()

        # CPU
        if hardware_id.startswith("/amdcpu") or "ryzen 7 5800x3d" in name.lower():
            temp_cat = find_category(node, "Temperatures")
            load_cat = find_category(node, "Load")
            clock_cat = find_category(node, "Clocks")
            power_cat = find_category(node, "Powers")

            if temp_cat:
                value = find_sensor(temp_cat, "Core (Tctl/Tdie)")
                if value is not None:
                    result["cpu_temp"] = value

            if load_cat:
                value = find_sensor(load_cat, "CPU Total")
                if value is not None:
                    result["cpu_load"] = value

            if clock_cat:
                value = find_sensor(clock_cat, "Cores (Average)")
                if value is not None:
                    result["cpu_clock"] = value

            if power_cat:
                value = find_sensor(power_cat, "Package")
                if value is not None:
                    result["cpu_power"] = value

        # GPU
        if hardware_id.startswith("/gpu-amd") or "radeon rx 9070" in name.lower():
            temp_cat = find_category(node, "Temperatures")
            load_cat = find_category(node, "Load")
            clock_cat = find_category(node, "Clocks")
            power_cat = find_category(node, "Powers")
            fan_cat = find_category(node, "Fans")
            data_cat = find_category(node, "Data")

            if temp_cat:
                result["gpu_temp"] = find_sensor(
                    temp_cat, "GPU Core"
                )

                result["gpu_hotspot"] = find_sensor(
                    temp_cat, "GPU Hot Spot"
                )

                result["gpu_memory_temp"] = find_sensor(
                    temp_cat, "GPU Memory"
                )

            if load_cat:
                result["gpu_load"] = find_sensor(
                    load_cat, "GPU Core"
                )

            if clock_cat:
                result["gpu_clock"] = find_sensor(
                    clock_cat, "GPU Core"
                )

            if power_cat:
                result["gpu_power"] = find_sensor(
                    power_cat, "GPU Package"
                )

            if fan_cat:
                result["gpu_fan"] = find_sensor(
                    fan_cat, "GPU Fan"
                )

            if data_cat:
                result["gpu_memory_used"] = find_sensor(
                    data_cat, "GPU Memory Used"
                )

        # SAMSUNG SSD
        if "samsung ssd 970 evo plus 1tb" in name.lower():
            result["drives"]["Samsung SSD 970 EVO Plus 1TB"] = (
                get_drive_data(node)
            )

        # CRUCIAL SSD
        if (
            "ct1000p3ssd8" in name.lower()
            or "crucial p3" in name.lower()
        ):
            result["drives"]["Crucial P3 1TB"] = (
                get_drive_data(node)
            )

        for child in node.get("Children", []):
            walk(child, current_path)

    walk(data)

    return result


# ==========================================
# SMART DIAGNOSTICS
# ==========================================

def check_temperature(name, value, warning, critical):
    if value is None:
        return f"UNAVAILABLE: {name} sensor"

    if value >= critical:
        return f"CRITICAL: {name} temperature is {value:.1f} °C"

    if value >= warning:
        return f"WARNING: {name} temperature is {value:.1f} °C"

    return f"OK: {name} temperature is {value:.1f} °C"


def check_health(name, value):
    if value is None:
        return f"UNAVAILABLE: {name} health sensor"

    if value <= 10:
        return f"CRITICAL: {name} health is {value:.0f}%"

    if value <= 25:
        return f"WARNING: {name} health is {value:.0f}%"

    return f"OK: {name} health is {value:.0f}%"


def run_smart_diagnostics(sensors):
    lines = []

    lines.append("NOVAPC SMART DIAGNOSTICS")
    lines.append("=" * 40)
    lines.append("")

    lines.append(
        check_temperature(
            "CPU",
            sensors["cpu_temp"],
            80,
            90
        )
    )

    lines.append("")

    lines.append(
        check_temperature(
            "GPU",
            sensors["gpu_temp"],
            80,
            90
        )
    )

    lines.append("")

    lines.append(
        check_temperature(
            "GPU HOT SPOT",
            sensors["gpu_hotspot"],
            95,
            105
        )
    )

    lines.append("")

    drive_names = [
        "Samsung SSD 970 EVO Plus 1TB",
        "Crucial P3 1TB"
    ]

    for drive_name in drive_names:
        drive = sensors["drives"].get(drive_name)

        if drive is None:
            lines.append(
                f"UNAVAILABLE: {drive_name} not detected"
            )
            lines.append("")
            continue

        lines.append(
            check_temperature(
                drive_name,
                drive["temperature"],
                55,
                70
            )
        )

        lines.append(
            check_health(
                drive_name,
                drive["life"]
            )
        )

        lines.append("")

    lines.append("=" * 40)
    lines.append("DIAGNOSTIC CHECK COMPLETED")

    return "\n".join(lines)


# ==========================================
# MAIN APPLICATION
# ==========================================

class NovaPC:

    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1100x780")
        self.root.minsize(900, 650)
        self.root.configure(bg=BG)

        self.sensors = None
        self.scan_text = ""

        self.create_interface()
        self.update_live_data()

    # ======================================
    # UI
    # ======================================

    def create_interface(self):

        header = tk.Frame(
            self.root,
            bg=BG
        )
        header.pack(fill="x", padx=25, pady=(20, 10))

        tk.Label(
            header,
            text="NOVAPC",
            font=("Segoe UI", 25, "bold"),
            fg=GREEN,
            bg=BG
        ).pack(side="left")

        tk.Label(
            header,
            text="DIAGNOSTICS 3.3",
            font=("Segoe UI", 12, "bold"),
            fg=WHITE,
            bg=BG
        ).pack(side="left", padx=12, pady=(10, 0))

        self.connection_label = tk.Label(
            header,
            text="SENSORS: CONNECTING...",
            font=("Segoe UI", 9, "bold"),
            fg=ORANGE,
            bg=BG
        )
        self.connection_label.pack(side="right", pady=12)

        # SYSTEM CARDS

        cards_frame = tk.Frame(
            self.root,
            bg=BG
        )
        cards_frame.pack(fill="x", padx=20, pady=10)

        self.cpu_load_label = self.create_card(
            cards_frame, "CPU LOAD"
        )

        self.ram_label = self.create_card(
            cards_frame, "RAM USAGE"
        )

        self.disk_label = self.create_card(
            cards_frame, "DISK C:"
        )

        # SENSOR CARDS

        sensor_frame = tk.Frame(
            self.root,
            bg=BG
        )
        sensor_frame.pack(fill="x", padx=20, pady=10)

        self.cpu_temp_label = self.create_card(
            sensor_frame, "CPU TEMP"
        )

        self.gpu_temp_label = self.create_card(
            sensor_frame, "GPU TEMP"
        )

        self.gpu_load_label = self.create_card(
            sensor_frame, "GPU LOAD"
        )

        # BUTTONS

        button_frame = tk.Frame(
            self.root,
            bg=BG
        )
        button_frame.pack(fill="x", padx=25, pady=15)

        self.scan_button = tk.Button(
            button_frame,
            text="SCAN SYSTEM",
            command=self.start_scan,
            bg=GREEN,
            fg="#101820",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=20,
            pady=10,
            cursor="hand2"
        )
        self.scan_button.pack(side="left", padx=(0, 10))

        tk.Button(
            button_frame,
            text="SMART DIAGNOSTICS",
            command=self.show_smart,
            bg=PANEL2,
            fg=WHITE,
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=20,
            pady=10,
            cursor="hand2"
        ).pack(side="left", padx=10)

        tk.Button(
            button_frame,
            text="EXPORT REPORT",
            command=self.export_report,
            bg=PANEL2,
            fg=WHITE,
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=20,
            pady=10,
            cursor="hand2"
        ).pack(side="left", padx=10)

        # OUTPUT

        output_frame = tk.Frame(
            self.root,
            bg=PANEL
        )
        output_frame.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=(5, 20)
        )

        tk.Label(
            output_frame,
            text="SYSTEM INFORMATION / DIAGNOSTICS",
            bg=PANEL,
            fg=GREEN,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", padx=15, pady=10)

        self.output = tk.Text(
            output_frame,
            bg="#0b1219",
            fg=WHITE,
            insertbackground=GREEN,
            font=("Consolas", 10),
            relief="flat",
            wrap="word",
            padx=12,
            pady=12
        )
        self.output.pack(
            fill="both",
            expand=True,
            padx=12,
            pady=(0, 12)
        )

        self.output.insert(
            "end",
            "Welcome to NovaPC Diagnostics 3.3\n\n"
            "LibreHardwareMonitor must be running "
            "with Remote Web Server enabled.\n\n"
            "Press SCAN SYSTEM to begin.\n"
        )

    def create_card(self, parent, title):

        card = tk.Frame(
            parent,
            bg=PANEL,
            padx=15,
            pady=15,
            highlightbackground="#304354",
            highlightthickness=1
        )

        card.pack(
            side="left",
            fill="both",
            expand=True,
            padx=5,
            pady=5
        )

        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 9, "bold"),
            fg=GREY,
            bg=PANEL
        ).pack(anchor="w")

        value = tk.Label(
            card,
            text="--",
            font=("Segoe UI", 22, "bold"),
            fg=GREEN,
            bg=PANEL
        )
        value.pack(anchor="w", pady=(8, 0))

        return value

    # ======================================
    # LIVE DATA
    # ======================================

    def update_live_data(self):

        try:
            cpu = psutil.cpu_percent(interval=None)

            memory = psutil.virtual_memory()
            ram = memory.percent

            disk = psutil.disk_usage("C:\\")
            disk_used = disk.percent

            self.cpu_load_label.config(
                text=f"{cpu:.1f}%"
            )

            self.ram_label.config(
                text=f"{ram:.1f}%"
            )

            self.disk_label.config(
                text=f"{disk_used:.1f}%"
            )

        except Exception:
            pass

        sensors = get_sensor_data()
        self.sensors = sensors

        if sensors["online"]:

            self.connection_label.config(
                text="SENSORS: ONLINE",
                fg=GREEN
            )

            cpu_temp = sensors["cpu_temp"]
            gpu_temp = sensors["gpu_temp"]
            gpu_load = sensors["gpu_load"]

            self.cpu_temp_label.config(
                text=(
                    f"{cpu_temp:.1f} °C"
                    if cpu_temp is not None else "--"
                )
            )

            self.gpu_temp_label.config(
                text=(
                    f"{gpu_temp:.1f} °C"
                    if gpu_temp is not None else "--"
                )
            )

            self.gpu_load_label.config(
                text=(
                    f"{gpu_load:.1f}%"
                    if gpu_load is not None else "--"
                )
            )

        else:

            self.connection_label.config(
                text="SENSORS: OFFLINE",
                fg=RED
            )

            self.cpu_temp_label.config(text="OFFLINE")
            self.gpu_temp_label.config(text="OFFLINE")
            self.gpu_load_label.config(text="OFFLINE")

        self.root.after(
            2000,
            self.update_live_data
        )

    # ======================================
    # SMART WINDOW
    # ======================================

    def show_smart(self):

        sensors = get_sensor_data()
        self.sensors = sensors

        if not sensors["online"]:
            messagebox.showwarning(
                "NovaPC Diagnostics",
                "LibreHardwareMonitor is offline.\n\n"
                "Open LibreHardwareMonitor and enable "
                "Options -> Remote Web Server -> Run."
            )
            return

        report = run_smart_diagnostics(sensors)

        self.output.delete("1.0", "end")
        self.output.insert("end", report)

        self.scan_text = report

    # ======================================
    # SYSTEM SCAN
    # ======================================

    def start_scan(self):

        self.scan_button.config(
            state="disabled",
            text="SCANNING..."
        )

        self.output.delete("1.0", "end")
        self.output.insert(
            "end",
            "Scanning system...\nPlease wait.\n"
        )

        thread = threading.Thread(
            target=self.scan_system,
            daemon=True
        )
        thread.start()

    def scan_system(self):

        lines = []

        lines.append("=" * 55)
        lines.append("NOVAPC SYSTEM SCAN")
        lines.append("=" * 55)
        lines.append("")

        lines.append(
            f"Date: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"
        )

        lines.append(
            f"Operating System: {platform.system()} {platform.release()}"
        )

        lines.append(
            f"Computer: {platform.node()}"
        )

        lines.append("")
        lines.append("HARDWARE INFORMATION")
        lines.append("-" * 40)

        lines.append(f"CPU: {get_cpu_name()}")
        lines.append(f"GPU: {get_gpu_name()}")
        lines.append(f"Motherboard: {get_motherboard()}")

        memory = psutil.virtual_memory()

        lines.append(
            f"RAM: {memory.total / (1024 ** 3):.1f} GB"
        )

        lines.append("")
        lines.append("STORAGE")
        lines.append("-" * 40)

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

        lines.append("")
        lines.append("HARDWARE SENSORS")
        lines.append("-" * 40)

        sensors = get_sensor_data()

        if sensors["online"]:

            lines.append(
                f"CPU Temperature: {sensors['cpu_temp']} °C"
            )

            lines.append(
                f"CPU Load: {sensors['cpu_load']}%"
            )

            lines.append(
                f"CPU Clock: {sensors['cpu_clock']} MHz"
            )

            lines.append(
                f"CPU Power: {sensors['cpu_power']} W"
            )

            lines.append("")

            lines.append(
                f"GPU Temperature: {sensors['gpu_temp']} °C"
            )

            lines.append(
                f"GPU Hot Spot: {sensors['gpu_hotspot']} °C"
            )

            lines.append(
                f"GPU Memory Temperature: {sensors['gpu_memory_temp']} °C"
            )

            lines.append(
                f"GPU Load: {sensors['gpu_load']}%"
            )

            lines.append(
                f"GPU Clock: {sensors['gpu_clock']} MHz"
            )

            lines.append(
                f"GPU Power: {sensors['gpu_power']} W"
            )

            lines.append(
                f"GPU Fan: {sensors['gpu_fan']} RPM"
            )

            lines.append(
                f"GPU Memory Used: {sensors['gpu_memory_used']} MB"
            )

            lines.append("")
            lines.append("SSD INFORMATION")
            lines.append("-" * 40)

            for drive_name in [
                "Samsung SSD 970 EVO Plus 1TB",
                "Crucial P3 1TB"
            ]:

                drive = sensors["drives"].get(drive_name)

                if drive:

                    lines.append(drive_name)

                    temp = drive["temperature"]
                    life = drive["life"]

                    lines.append(
                        f"Composite Temperature: "
                        f"{temp if temp is not None else 'Unavailable'} °C"
                    )

                    lines.append(
                        f"Drive Health: "
                        f"{life if life is not None else 'Unavailable'}%"
                    )

                    lines.append("")

                else:
                    lines.append(
                        f"{drive_name}: NOT DETECTED"
                    )

        else:
            lines.append(
                "LibreHardwareMonitor: OFFLINE"
            )

        lines.append("")
        lines.append("=" * 55)
        lines.append("SCAN COMPLETED")

        report = "\n".join(lines)

        self.root.after(
            0,
            lambda: self.finish_scan(report)
        )

    def finish_scan(self, report):

        self.output.delete("1.0", "end")
        self.output.insert("end", report)

        self.scan_text = report

        self.scan_button.config(
            state="normal",
            text="SCAN SYSTEM"
        )

    # ======================================
    # EXPORT
    # ======================================

    def export_report(self):

        content = self.output.get(
            "1.0",
            "end"
        ).strip()

        if not content:
            messagebox.showwarning(
                "NovaPC",
                "There is no report to export."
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
            with open(
                path,
                "w",
                encoding="utf-8"
            ) as file:
                file.write(content)

            messagebox.showinfo(
                "NovaPC Diagnostics",
                f"Report saved successfully:\n{path}"
            )

        except Exception as error:
            messagebox.showerror(
                "Export Error",
                str(error)
            )


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":

    root = tk.Tk()

    app = NovaPC(root)

    root.mainloop()
