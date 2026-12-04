"""Generate realistic Aluminium Foundry & Rolling Plant sample datasets (.xlsx, .json, .csv).

Directly mirrors the full Aluminium Plant reference hierarchy:
  Aluminum Plant
    ├── Foundry (Scrap collection area -> SmartBins, ReMelting -> MeltingFurnaces/HoldingFurnace/MaterialInputBins, MillingAndSawing -> ScrapBins)
    ├── Ingots (IngotLocation storing AluminiumIngots)
    ├── HotRolling (HotRollingMill + AGC/AFC Controller, Spooling -> SpoolingMachine & ConsumableBins)
    ├── RollingOperations (StableRolling, ColdRolling -> ColdRollingMill & ScrapBins)
    └── FinishingSection (PackagingBins storing PackagingConsumables, WasteCollection)
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook

SAMPLES_DIR = Path(__file__).resolve().parent


def build_aluminium_sample_tables() -> dict[str, list[dict[str, Any]]]:
    """Return grouped-by-class plant records (used to generate .xlsx, .json, and .csv samples)."""
    return {
        "Industry": [
            {"name": "ind_aluminium", "entityId": "aluminium-metallurgy", "displayName": "Aluminium Foundry & Rolling"},
        ],
        "Site": [
            {
                "name": "site_west_india",
                "entityId": "site-west-01",
                "displayName": "Western Industrial Campus",
                "timezone": "Asia/Kolkata",
                "belongsToIndustry": "ind_aluminium",
            },
        ],
        "ManufacturingUnit": [
            {
                "name": "aluminum_plant_01",
                "entityId": "al-plant-01",
                "displayName": "Aluminum Plant 01",
                "partOfSite": "site_west_india",
            },
        ],
        "FoundrySection": [
            {"name": "sec_foundry", "entityId": "sec-foundry", "displayName": "Foundry", "partOfUnit": "aluminum_plant_01"},
            {"name": "sec_remelting", "entityId": "sec-remelting", "displayName": "ReMelting", "partOfSection": "sec_foundry"},
            {"name": "sec_milling_sawing", "entityId": "sec-milling-sawing", "displayName": "MillingAndSawing", "partOfSection": "sec_foundry"},
        ],
        "RollingSection": [
            {"name": "sec_hot_rolling", "entityId": "sec-hot-rolling", "displayName": "HotRolling", "partOfUnit": "aluminum_plant_01"},
            {"name": "sec_spooling", "entityId": "sec-spooling", "displayName": "Spooling", "partOfSection": "sec_hot_rolling"},
            {"name": "sec_rolling_ops", "entityId": "sec-rolling-ops", "displayName": "RollingOperations", "partOfUnit": "aluminum_plant_01"},
            {"name": "sec_stable_rolling", "entityId": "sec-stable-rolling", "displayName": "StableRolling", "partOfSection": "sec_rolling_ops"},
            {"name": "sec_cold_rolling", "entityId": "sec-cold-rolling", "displayName": "ColdRolling", "partOfSection": "sec_rolling_ops"},
        ],
        "FinishingSection": [
            {"name": "sec_finishing", "entityId": "sec-finishing", "displayName": "FinishingSection", "partOfUnit": "aluminum_plant_01"},
            {"name": "sec_waste_collection", "entityId": "sec-waste-collection", "displayName": "WasteCollection", "partOfSection": "sec_finishing"},
        ],
        "StorageArea": [
            {"name": "sec_scrap_collection", "entityId": "sec-scrap-collection", "displayName": "Scrap Collection Area", "partOfSection": "sec_foundry"},
            {"name": "sec_ingots", "entityId": "sec-ingots", "displayName": "Ingots", "partOfUnit": "aluminum_plant_01"},
            {"name": "sec_ingot_location", "entityId": "sec-ingot-location", "displayName": "IngotLocation", "partOfSection": "sec_ingots", "storesMaterial": "mat_al_ingot"},
        ],
        "AluminiumScrap": [
            {"name": "mat_al_scrap", "entityId": "mat-al-scrap", "displayName": "Aluminium Process Scrap", "alloyGrade": "AA6061", "scrapCategory": "clean_trim"},
        ],
        "AluminiumIngot": [
            {"name": "mat_al_ingot", "entityId": "mat-al-ingot", "displayName": "Cast Aluminium Ingot", "alloyGrade": "AA6061"},
        ],
        "PackagingConsumable": [
            {"name": "mat_pkg_consumables", "entityId": "mat-pkg-consumables", "displayName": "Packaging Consumables (Straps & Film)"},
        ],
        "MQTTEndpoint": [
            {"name": "ep_smartbin_01", "mqttTopic": "aluminium/foundry/scrap/smartbin-01/weight", "protocol": "MQTT", "qosLevel": 1},
            {"name": "ep_smartbin_02", "mqttTopic": "aluminium/foundry/scrap/smartbin-02/weight", "protocol": "MQTT", "qosLevel": 1},
            {"name": "ep_furnace_01", "mqttTopic": "aluminium/foundry/remelting/furnace-01/temp", "protocol": "MQTT", "qosLevel": 1},
            {"name": "ep_hotmill_01", "mqttTopic": "aluminium/hotrolling/mill-01/gauge", "protocol": "MQTT", "qosLevel": 1},
        ],
        "TwinMetadata": [
            {"name": "twin_smartbin_01", "dittoThingId": "aluminium:smartbin-01", "dittoNamespace": "aluminium"},
            {"name": "twin_furnace_01", "dittoThingId": "aluminium:furnace-01", "dittoNamespace": "aluminium"},
            {"name": "twin_hotmill_01", "dittoThingId": "aluminium:hotmill-01", "dittoNamespace": "aluminium"},
        ],
        "MeltingFurnace": [
            {
                "name": "furnace_remelt_01",
                "entityId": "furnace-01",
                "displayName": "ReMelt Furnace 01",
                "ratedCapacity": 5000.0,
                "capacityUnit": "kg",
                "moltenCapacityKg": 5000.0,
                "targetMeltTempC": 745.0,
                "maxTempC": 820.0,
                "alloyGrade": "AA6061",
                "locatedInSection": "sec_remelting",
                "hasEndpoint": "ep_furnace_01",
                "hasTwinMetadata": "twin_furnace_01",
                "feedsInto": "holding_furnace_01",
            },
            {
                "name": "furnace_remelt_02",
                "entityId": "furnace-02",
                "displayName": "Auxiliary Melt Furnace 02",
                "ratedCapacity": 2500.0,
                "capacityUnit": "kg",
                "moltenCapacityKg": 2500.0,
                "targetMeltTempC": 665.0,
                "maxTempC": 750.0,
                "alloyGrade": "AA1050",
                "locatedInSection": "sec_remelting",
                "feedsInto": "holding_furnace_01",
            },
        ],
        "HoldingFurnace": [
            {
                "name": "holding_furnace_01",
                "entityId": "holding-01",
                "displayName": "Holding Furnace 01",
                "ratedCapacity": 6000.0,
                "capacityUnit": "kg",
                "moltenCapacityKg": 6000.0,
                "targetMeltTempC": 710.0,
                "locatedInSection": "sec_remelting",
            },
        ],
        "HotRollingMill": [
            {
                "name": "hot_rolling_mill_01",
                "entityId": "hotmill-01",
                "displayName": "Hot Rolling Mill 01",
                "targetGaugeMm": 6.5,
                "rollForceKn": 18500.0,
                "locatedInSection": "sec_hot_rolling",
                "hasEndpoint": "ep_hotmill_01",
                "hasTwinMetadata": "twin_hotmill_01",
                "feedsInto": "spooler_01",
            },
        ],
        "SpoolingMachine": [
            {
                "name": "spooler_01",
                "entityId": "spooler-01",
                "displayName": "Hot Strip Spooler 01",
                "locatedInSection": "sec_spooling",
            },
        ],
        "ColdRollingMill": [
            {
                "name": "cold_rolling_mill_01",
                "entityId": "coldmill-01",
                "displayName": "Cold Rolling Mill 01",
                "targetGaugeMm": 0.45,
                "rollForceKn": 9200.0,
                "locatedInSection": "sec_cold_rolling",
            },
        ],
        "AGCAFCController": [
            {
                "name": "agc_afc_hot_01",
                "entityId": "agc-afc-hot-01",
                "displayName": "Hot Mill AGC/AFC Controller",
                "controlsAsset": "hot_rolling_mill_01",
            },
            {
                "name": "agc_afc_cold_01",
                "entityId": "agc-afc-cold-01",
                "displayName": "Cold Mill AGC/AFC Controller",
                "controlsAsset": "cold_rolling_mill_01",
            },
        ],
        "SmartBin": [
            {
                "name": "smart_bin_01",
                "entityId": "smartbin-01",
                "displayName": "Foundry Scrap SmartBin 01",
                "ratedCapacity": 450.0,
                "capacityUnit": "kg",
                "alertThresholdPercent": 85.0,
                "locatedInSection": "sec_scrap_collection",
                "storesMaterial": "mat_al_scrap",
                "hasEndpoint": "ep_smartbin_01",
                "hasTwinMetadata": "twin_smartbin_01",
            },
            {
                "name": "smart_bin_02",
                "entityId": "smartbin-02",
                "displayName": "Foundry Scrap SmartBin 02",
                "ratedCapacity": 200.0,
                "capacityUnit": "kg",
                "alertThresholdPercent": 80.0,
                "locatedInSection": "sec_scrap_collection",
                "storesMaterial": "mat_al_scrap",
                "hasEndpoint": "ep_smartbin_02",
            },
        ],
        "MaterialInputBin": [
            {
                "name": "mat_input_bin_01",
                "entityId": "inputbin-01",
                "displayName": "ReMelt Charge Input Bin 01",
                "ratedCapacity": 1000.0,
                "capacityUnit": "kg",
                "locatedInSection": "sec_remelting",
                "storesMaterial": "mat_al_scrap",
            },
        ],
        "ScrapBin": [
            {
                "name": "scrap_bin_milling_01",
                "entityId": "scrap-milling-01",
                "displayName": "Milling & Sawing Scrap Bin 01",
                "ratedCapacity": 500.0,
                "capacityUnit": "kg",
                "locatedInSection": "sec_milling_sawing",
                "storesMaterial": "mat_al_scrap",
            },
            {
                "name": "scrap_bin_coldroll_01",
                "entityId": "scrap-coldroll-01",
                "displayName": "Cold Rolling Scrap Bin 01",
                "ratedCapacity": 350.0,
                "capacityUnit": "kg",
                "locatedInSection": "sec_cold_rolling",
                "storesMaterial": "mat_al_scrap",
            },
        ],
        "ConsumableBin": [
            {
                "name": "consumable_bin_spool_01",
                "entityId": "cons-spool-01",
                "displayName": "Spooling Consumable Bin 01",
                "ratedCapacity": 150.0,
                "capacityUnit": "kg",
                "locatedInSection": "sec_spooling",
            },
        ],
        "PackagingBin": [
            {
                "name": "packaging_bin_01",
                "entityId": "pkg-bin-01",
                "displayName": "Finishing Packaging Bin 01",
                "ratedCapacity": 250.0,
                "capacityUnit": "kg",
                "locatedInSection": "sec_finishing",
                "storesMaterial": "mat_pkg_consumables",
            },
        ],
        "Thermocouple": [
            {
                "name": "tc_furnace_01",
                "entityId": "tc-furnace-01",
                "displayName": "Furnace 01 Molten Thermocouple",
                "samplingIntervalSec": 2.0,
                "monitorsAsset": "furnace_remelt_01",
            },
        ],
        "LoadCell": [
            {
                "name": "lc_smartbin_01",
                "entityId": "lc-smartbin-01",
                "displayName": "SmartBin 01 Load Cell",
                "samplingIntervalSec": 5.0,
                "monitorsAsset": "smart_bin_01",
            },
            {
                "name": "lc_smartbin_02",
                "entityId": "lc-smartbin-02",
                "displayName": "SmartBin 02 Load Cell",
                "samplingIntervalSec": 5.0,
                "monitorsAsset": "smart_bin_02",
            },
        ],
        "ThicknessGauge": [
            {
                "name": "gauge_hotmill_01",
                "entityId": "gauge-hotmill-01",
                "displayName": "Hot Mill X-Ray Thickness Gauge",
                "samplingIntervalSec": 0.5,
                "monitorsAsset": "hot_rolling_mill_01",
            },
        ],
    }


def generate_all_samples(output_dir: Path = SAMPLES_DIR) -> dict[str, str]:
    """Write aluminium_plant.xlsx (multi-sheet), aluminium_plant.json, and aluminium_plant.csv."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tables = build_aluminium_sample_tables()

    # 1. JSON (grouped by class)
    json_path = output_dir / "aluminium_plant.json"
    json_payload = {"domain": "aluminium", "version": "1.0.0", **tables}
    json_path.write_text(json.dumps(json_payload, indent=2) + "\n", encoding="utf-8")

    # 2. Multi-sheet Excel (.xlsx)
    xlsx_path = output_dir / "aluminium_plant.xlsx"
    wb = Workbook()
    first = True
    for cls_name, rows in tables.items():
        ws = wb.active if first else wb.create_sheet(title=cls_name[:31])
        if first:
            ws.title = cls_name[:31]
            first = False
        headers: list[str] = []
        for r in rows:
            for k in r:
                if k not in headers:
                    headers.append(k)
        ws.append(headers)
        for r in rows:
            ws.append([r.get(h, "") for h in headers])
    wb.save(str(xlsx_path))

    # 3. Unified flat CSV (.csv)
    csv_path = output_dir / "aluminium_plant.csv"
    flat_rows: list[dict[str, Any]] = []
    all_headers: list[str] = ["class", "name"]
    for cls_name, rows in tables.items():
        for r in rows:
            item = {"class": cls_name, **r}
            flat_rows.append(item)
            for k in item:
                if k not in all_headers:
                    all_headers.append(k)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=all_headers)
        writer.writeheader()
        for row in flat_rows:
            writer.writerow({h: row.get(h, "") for h in all_headers})

    return {
        "xlsx": str(xlsx_path),
        "json": str(json_path),
        "csv": str(csv_path),
        "entity_count": str(len(flat_rows)),
    }


if __name__ == "__main__":
    out = generate_all_samples()
    print(f"Generated Aluminium Plant sample datasets ({out['entity_count']} entities): {out}")
