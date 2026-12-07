"""Factual record selection and an explicitly hypothetical transport calculation."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from urllib.parse import urlparse


MATERIAL_LABELS = {
    "aluminium_dross": "Aluminium dross",
    "aluminium_scrap": "Aluminium process scrap",
}


@dataclass(frozen=True)
class Record:
    id: str
    facility_id: str
    facility: str
    locality: str
    district: str
    state: str
    latitude: float
    longitude: float
    coordinate_precision: str
    coordinate_source_url: str
    material: str
    material_detail: str
    availability_note: str
    quantity_tonnes: float
    financial_year: str
    metric: str
    source: dict

    @property
    def position(self):
        return [self.longitude, self.latitude]

    @property
    def display_name(self):
        return f"{self.locality} · {self.facility}"


def _finite(value, name, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return float(value)


def validate_record(raw):
    record = Record(**raw)
    for key in ("id", "facility_id", "facility", "locality", "district", "state", "coordinate_precision"):
        if not isinstance(getattr(record, key), str) or not getattr(record, key).strip():
            raise ValueError(f"Missing record field: {key}")
    latitude = _finite(record.latitude, "latitude")
    longitude = _finite(record.longitude, "longitude")
    if not (6 <= latitude <= 38 and 68 <= longitude <= 98):
        raise ValueError(f"{record.id}: coordinates outside the India context")
    _finite(record.quantity_tonnes, "quantity_tonnes", 0)
    if record.material not in MATERIAL_LABELS or record.metric != "annual_generation":
        raise ValueError("Only explicitly reported aluminium-specific annual generation belongs in this layer")
    year = re.fullmatch(r"(20\d{2})-(\d{2})", record.financial_year)
    if not year or (int(year[1]) + 1) % 100 != int(year[2]):
        raise ValueError(f"Invalid financial year: {record.financial_year}")
    source = record.source
    for field in ("url", "title", "publisher", "table", "row", "verified_on"):
        if not isinstance(source.get(field), str) or not source[field].strip():
            raise ValueError(f"{record.id}: missing source {field}")
    if not isinstance(source.get("page"), int) or isinstance(source["page"], bool) or source["page"] < 1:
        raise ValueError("Source page must be a positive, one-based PDF page number")
    for url in (source["url"], record.coordinate_source_url):
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Evidence URLs must be absolute HTTPS URLs")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", source["verified_on"]):
        raise ValueError("Source review date must use YYYY-MM-DD")
    return record


def load_catalogue(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    records = tuple(validate_record(raw) for raw in data["records"])
    ids = [record.id for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate record identifier")
    keys = [(r.facility_id, r.material, r.financial_year, r.metric) for r in records]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate facility/material/year would double count generation")
    return data, records


def select_records(records, *, period="Latest verified per site", materials=None, states=None, search=""):
    selected = [r for r in records if (not materials or r.material in materials)
                and (not states or r.state in states)
                and search.casefold() in f"{r.facility} {r.locality} {r.district} {r.state}".casefold()]
    if period == "Latest verified per site":
        latest = {}
        for record in selected:
            key = (record.facility_id, record.material)
            if key not in latest or record.financial_year > latest[key].financial_year:
                latest[key] = record
        selected = list(latest.values())
    else:
        selected = [r for r in selected if r.financial_year == period]
    return tuple(sorted(selected, key=lambda r: (-r.quantity_tonnes, r.id)))


def haversine_km(lat_a, lon_a, lat_b, lon_b):
    for value, name in ((lat_a, "latitude"), (lat_b, "latitude"), (lon_a, "longitude"), (lon_b, "longitude")):
        _finite(value, name)
        limit = 90 if name == "latitude" else 180
        if not (-limit <= value <= limit):
            raise ValueError(f"Invalid {name}")
    lat1, lat2 = math.radians(lat_a), math.radians(lat_b)
    dlat = lat2 - lat1
    dlon = math.radians(lon_b - lon_a)
    chord = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(chord)))


def transport_estimate(source, foundry_lat, foundry_lon, shipment_tonnes, rupees_per_tonne_km, distance_factor, collection_per_tonne):
    shipment = _finite(shipment_tonnes, "shipment_tonnes", 0)
    rate = _finite(rupees_per_tonne_km, "rupees_per_tonne_km", 0)
    factor = _finite(distance_factor, "distance_factor", 1)
    collection = _finite(collection_per_tonne, "collection_per_tonne", 0)
    direct = haversine_km(source.latitude, source.longitude, foundry_lat, foundry_lon)
    modelled = direct * factor
    haulage = shipment * modelled * rate
    handling = shipment * collection
    return {"straight_line_km": direct, "modelled_distance_km": modelled,
            "haulage_rupees": haulage, "collection_rupees": handling,
            "total_rupees": haulage + handling,
            "per_tonne_rupees": modelled * rate + collection,
            "shipment_tonnes": shipment}


def comparable_total(records):
    """Never present mixed years or material streams as one annual total."""
    groups = {(r.financial_year, r.material) for r in records}
    return sum(r.quantity_tonnes for r in records) if len(groups) == 1 else None
