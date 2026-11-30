# NovaPC Diagnostics

**Hardware Monitoring & Smart Diagnostics for Windows**

NovaPC Diagnostics is a Python-based desktop application designed to monitor PC hardware, track system performance, and detect potential hardware issues.
## Application Screenshot

![NovaPC Diagnostics](screenshots/screenshot.png)

## Features

- Live CPU monitoring
- RAM usage monitoring
- Disk usage monitoring
- CPU temperature monitoring
- GPU temperature and load monitoring
- GPU Hot Spot monitoring
- SSD temperature monitoring
- SSD health monitoring
- Smart hardware diagnostics
- System scan
- Diagnostic report export
- Dark Gaming UI with neon green accents

## Hardware Monitoring

The application uses **LibreHardwareMonitor** to retrieve hardware sensor information.

Supported monitoring includes:
- CPU temperatures
- GPU temperatures and utilization
- GPU Hot Spot
- SSD temperatures
- SSD health status

## Requirements

- Windows 10 / Windows 11
- Python 3.10+
- LibreHardwareMonitor
- psutil

## Installation

Clone the repository:

```bash
git clone https://github.com/wan3to/NovaPC-Diagnostics.git
```

Open the project folder:

```bash
cd NovaPC-Diagnostics
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Running the Application

1. Start LibreHardwareMonitor as Administrator.
2. Enable its Remote Web Server.
3. Make sure the server is available at:

```text
http://localhost:8085/data.json
```

4. Run NovaPC Diagnostics:

```bash
python main.py
```

## Project Structure

```text
NovaPC-Diagnostics/
│
├── main.py
├── requirements.txt
├── README.md
└── .gitignore
```

## Developer

**NovaPC**

GitHub: https://github.com/wan3to

## License

No license has been specified yet.