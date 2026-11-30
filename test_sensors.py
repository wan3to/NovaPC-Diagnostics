
import json
import urllib.request


URL = "http://localhost:8085/data.json"


def run_smart_diagnostics(self):
    data = self.sensor_data
    results = []

    # CPU

    results.append(
        self.check_temperature(
            "CPU",
            data.get("cpu_temp"),
            80,
            90
        )
    )

    # GPU

    results.append(
        self.check_temperature(
            "GPU",
            data.get("gpu_temp"),
            80,
            90
        )
    )

    # GPU HOT SPOT

    results.append(
        self.check_temperature(
            "GPU HOT SPOT",
            data.get("gpu_hotspot"),
            95,
            105
        )
    )

    # SSD DIAGNOSTICS

    for drive in data.get("drives", []):

        name = drive["name"]

        temperature = drive.get("temperature")
        life = drive.get("life")

        if temperature is not None:
            results.append(
                self.check_temperature(
                    name,
                    temperature,
                    55,
                    70
                )
            )

        if life is not None:

            if life <= 10:
                results.append(
                    f"CRITICAL: {name} health is {life:.0f}%"
                )

            elif life <= 25:
                results.append(
                    f"WARNING: {name} health is {life:.0f}%"
                )

            else:
                results.append(
                    f"OK: {name} health is {life:.0f}%"
                )

        if temperature is None and life is None:
            results.append(
                f"SSD SENSOR DATA UNAVAILABLE: {name}"
            )

    return results
