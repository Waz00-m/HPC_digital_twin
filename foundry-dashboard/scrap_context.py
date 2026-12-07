"""Categorical, traceable scrap context; deliberately not an aluminium inventory."""
import json
import math
from pathlib import Path
from urllib.parse import urlparse

KIND_LABELS = {
    "aluminium_recycling_cluster": "Aluminium recycling cluster",
    "vehicle_scrapping": "Vehicle-scrapping context (mixed materials)",
    "nonferrous_network": "Non-ferrous recycling network",
}


def load_scrap_context(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    sources = data["sources"]
    ids = set()
    for source in sources.values():
        url = urlparse(source["url"])
        if url.scheme != "https" or not url.netloc or not source.get("period"):
            raise ValueError("Context sources need an HTTPS URL and explicit observation period")
    for group in ("places", "regions"):
        for row in data[group]:
            if row["id"] in ids:
                raise ValueError("Duplicate scrap-context identifier")
            ids.add(row["id"])
            # These entries cannot quietly turn into city tonnage or feedstock.
            if any(key in row for key in ("quantity_tonnes", "weight", "available_stock_tonnes", "supply_multiplier")):
                raise ValueError("Categorical context must not contain inferred quantities or weights")
            if group == "places":
                lat, lon = row["latitude"], row["longitude"]
                if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
                        and math.isfinite(lat) and math.isfinite(lon) and 6 <= lat <= 38 and 68 <= lon <= 98):
                    raise ValueError("Invalid context locality coordinate")
                if not isinstance(row.get("geonames_id"), int):
                    raise ValueError("Context locality coordinates need a gazetteer identifier")
            elif "latitude" in row or "longitude" in row:
                raise ValueError("A regional observation must not become a fabricated city point")
            if not row.get("geographic_scope") or not row.get("evidence"):
                raise ValueError("Context entries need a scope and evidence")
            for observation in row["evidence"]:
                if observation["kind"] not in KIND_LABELS or observation["source_id"] not in sources:
                    raise ValueError("Unknown context kind or source")
    return data


def context_table(data):
    return [dict(Place=row["name"], State=row["state"], Evidence=KIND_LABELS[e["kind"]],
                 Period=data["sources"][e["source_id"]]["period"],
                 Scope=row["geographic_scope"],
                 Source=data["sources"][e["source_id"]]["url"] +
                 (f"#page={data['sources'][e['source_id']]['page']}" if data["sources"][e["source_id"]].get("page") else ""))
            for group in ("places", "regions") for row in data[group] for e in row["evidence"]]
