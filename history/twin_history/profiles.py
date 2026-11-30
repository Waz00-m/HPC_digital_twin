"""Resource bounds shared by laptop and HPC commands."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_profile(value="laptop"):
    path = Path(value)
    if not path.is_file():
        path = ROOT / "profiles" / (str(value) + ".json")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    required = {"name", "warehouses", "bins_per_warehouse", "steps", "simulation_step_seconds", "batch_size",
                "workers", "max_rows_per_task", "row_budget", "capacity_kg", "alert_percent", "seed"}
    if set(data) != required:
        raise ValueError("Profile must contain exactly: " + ", ".join(sorted(required)))
    for key, maximum in (("warehouses", 10000), ("bins_per_warehouse", 10000), ("steps", 100000),
            ("simulation_step_seconds", 3600), ("batch_size", 10000), ("workers", 256),
            ("max_rows_per_task", 1000000), ("row_budget", 100000000), ("seed", 2147483647)):
        if not isinstance(data[key], int) or isinstance(data[key], bool) or not 1 <= data[key] <= maximum:
            raise ValueError(key + " must be a whole number from 1 to " + str(maximum))
    for key in ("capacity_kg", "alert_percent"):
        if not isinstance(data[key], (float, int)) or isinstance(data[key], bool) or not math.isfinite(data[key]) or data[key] <= 0:
            raise ValueError(key + " must be positive and finite.")
    if data["alert_percent"] > 100 or data["warehouses"] * data["bins_per_warehouse"] > 1000000:
        raise ValueError("Threshold must be at most 100 percent; fleet limit is one million bins.")
    if data["warehouses"] * data["bins_per_warehouse"] * data["steps"] > data["row_budget"]:
        raise ValueError("Generated history exceeds the profile row budget; reduce steps or deliberately change its budget.")
    if not isinstance(data["name"], str) or not data["name"]:
        raise ValueError("Profile needs a name.")
    return data


def describe(profile):
    bins = profile["warehouses"] * profile["bins_per_warehouse"]
    return {**profile, "total_bins": bins, "total_things": bins + profile["warehouses"],
            "generated_bin_rows": bins * profile["steps"],
            "logical_readings_per_second": bins / profile["simulation_step_seconds"],
            "measured_realtime_throughput": None,
            "note": "Offline virtual time is separate from wall-clock execution; this plan is not a throughput result."}
