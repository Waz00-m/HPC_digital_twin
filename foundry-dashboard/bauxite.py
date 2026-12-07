"""Bauxite is a separate mineral resource, not recycled aluminium or waste."""
from dataclasses import dataclass
import json
from pathlib import Path


PLANT_ROUTES = {
    "Integrated (ore + scrap)": {"ore", "scrap"},
    "Scrap-based": {"scrap"},
    "Ore-based": {"ore"},
}


@dataclass(frozen=True)
class MineSite:
    id: str
    facility: str
    locality: str
    district: str
    state: str
    latitude: float
    longitude: float
    coordinate_precision: str
    coordinate_source_url: str
    source: dict
    availability_note: str

    @property
    def position(self):
        return [self.longitude, self.latitude]

    @property
    def display_name(self):
        return f"Bauxite · {self.facility}"


def load_bauxite(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    states = data["states"]
    if len({row["state"] for row in states}) != len(states):
        raise ValueError("Bauxite state names must be unique")
    for row in states:
        if any(not isinstance(row[key], int) or row[key] < 0 for key in ("reporting_mines", "associated_mines", "production_tonnes")):
            raise ValueError("Bauxite state counts and production must be nonnegative integers")
    if sum(row["reporting_mines"] for row in states) != data["national_reporting_mines"]:
        raise ValueError("Bauxite state counts do not reconcile with the source's national total")
    if sum(row["associated_mines"] for row in states) != data["national_associated_mines"]:
        raise ValueError("Associated bauxite mine counts do not reconcile with the source total")
    if sum(row["production_tonnes"] for row in states) != data["national_production_tonnes"]:
        raise ValueError("Bauxite state production does not reconcile with the source's national total")
    sites = tuple(MineSite(**row) for row in data["mine_sites"])
    if len({site.id for site in sites}) != len(sites):
        raise ValueError("Bauxite mine site identifiers must be unique")
    for site in sites:
        if not (-90 <= site.latitude <= 90 and -180 <= site.longitude <= 180):
            raise ValueError(f"Bauxite mine coordinates are invalid: {site.id}")
    return data, sites


def route_sources(plant_route, waste_records, mine_sites):
    routes = PLANT_ROUTES[plant_route]
    return tuple(waste_records if "scrap" in routes else ()) + tuple(mine_sites if "ore" in routes else ())


def state_features(geojson, data, metric="reporting_mines", selected_states=()):
    rows = {row["state"]: row for row in data["states"]}
    maximum = max((row[metric] for row in rows.values()), default=1) or 1
    features = []
    for feature in geojson["features"]:
        state = feature["properties"]["name"]
        row = rows.get(state)
        if row and (not selected_states or state in selected_states):
            fraction = (row[metric] / maximum) ** 0.5
            colour = [round(a + (b-a) * fraction) for a, b in zip((255, 243, 211), (188, 80, 15))] + [215]
            tooltip = (f"{state}\nReporting bauxite mines: {row['reporting_mines']}\n"
                       f"Associated mines, separate: {row.get('associated_mines', 0)}\n"
                       f"Bauxite production: {row['production_tonnes']:,.0f} t\n"
                       f"FY {data['financial_year']} (provisional) · Indian Bureau of Mines\n"
                       "State totals, not individual mine locations or available supply")
        elif row:
            colour = [233, 240, 243, 255]
            tooltip = f"{state}\nOutside the selected state filter. Clear the filter to show its published bauxite figures."
        else:
            colour = [233, 240, 243, 255]
            tooltip = f"{state}\nNot listed in the selected IBM bauxite reporting-mine table.\nNo invented mine count or ore quantity is assigned."
        features.append({**feature, "properties": {"name": state, "fill": colour, "tooltip": tooltip}})
    return {"type": "FeatureCollection", "features": features}
