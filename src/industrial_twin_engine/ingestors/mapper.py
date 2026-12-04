"""Smart schema-guided column mapper & preview helper (`mapper.py`).

Inspects headers from uploaded `.xlsx`, `.csv`, `.json`, or SQL tables and
automatically suggests mappings to the active Layer 1 + Layer 2A ontology
classes, DataProperties, and ObjectProperties discovered by `OntologyManager`.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from typing import Any

from openpyxl import load_workbook

from industrial_twin_engine.ontology.manager import OntologyManager

NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# When a column matches an abstract parent property verbatim (e.g. `monitors`),
# prefer the concrete sub-property expected by SHACL and inverse OWL axioms.
CONCRETE_PROPERTY_PREFERENCE: dict[str, str] = {
    "monitors": "monitorsAsset",
}

# Universal industrial header synonyms -> canonical Layer 1 / Layer 2A names.
# Applied only if the target property exists in the loaded ontology schema (or is a reserved key).
UNIVERSAL_SYNONYMS: dict[str, tuple[str, str]] = {
    # Reserved record keys
    "class": ("class", "reserved"),
    "classname": ("class", "reserved"),
    "owlclass": ("class", "reserved"),
    "assettype": ("class", "reserved"),
    "entitytype": ("class", "reserved"),
    "equipmenttype": ("class", "reserved"),
    "type": ("class", "reserved"),
    "category": ("class", "reserved"),
    "name": ("name", "reserved"),
    "individual": ("name", "reserved"),
    "individualname": ("name", "reserved"),
    "extraclasses": ("extra_classes", "reserved"),
    # Identity
    "id": ("entityId", "data"),
    "entityid": ("entityId", "data"),
    "assetid": ("entityId", "data"),
    "binid": ("entityId", "data"),
    "equipmentid": ("entityId", "data"),
    "sensorid": ("entityId", "data"),
    "deviceid": ("entityId", "data"),
    "code": ("entityId", "data"),
    "assetcode": ("entityId", "data"),
    "equipmentcode": ("entityId", "data"),
    "displayname": ("displayName", "data"),
    "label": ("displayName", "data"),
    "title": ("displayName", "data"),
    "tag": ("assetTag", "data"),
    "assettag": ("assetTag", "data"),
    "serial": ("serialNumber", "data"),
    "serialno": ("serialNumber", "data"),
    "serialnumber": ("serialNumber", "data"),
    # Capacity & Thresholds
    "capacity": ("ratedCapacity", "data"),
    "capacitykg": ("ratedCapacity", "data"),
    "maxkg": ("ratedCapacity", "data"),
    "maxload": ("ratedCapacity", "data"),
    "maxloadkg": ("ratedCapacity", "data"),
    "ratedcapacity": ("ratedCapacity", "data"),
    "ratedcapacitykg": ("ratedCapacity", "data"),
    "unit": ("capacityUnit", "data"),
    "capacityunit": ("capacityUnit", "data"),
    "powerkw": ("ratedPowerKw", "data"),
    "ratedpower": ("ratedPowerKw", "data"),
    "ratedpowerkw": ("ratedPowerKw", "data"),
    "threshold": ("alertThresholdPercent", "data"),
    "alertthreshold": ("alertThresholdPercent", "data"),
    "alertthresholdpct": ("alertThresholdPercent", "data"),
    "alertthresholdpercent": ("alertThresholdPercent", "data"),
    "alertpct": ("alertThresholdPercent", "data"),
    "alertpercent": ("alertThresholdPercent", "data"),
    # Telemetry & Ditto
    "topic": ("mqttTopic", "data"),
    "mqtt": ("mqttTopic", "data"),
    "mqtttopic": ("mqttTopic", "data"),
    "broker": ("brokerUrl", "data"),
    "brokerurl": ("brokerUrl", "data"),
    "qos": ("qosLevel", "data"),
    "qoslevel": ("qosLevel", "data"),
    "samplingsec": ("samplingIntervalSec", "data"),
    "samplinginterval": ("samplingIntervalSec", "data"),
    "samplingintervalsec": ("samplingIntervalSec", "data"),
    "thingid": ("dittoThingId", "data"),
    "dittothingid": ("dittoThingId", "data"),
    "namespace": ("dittoNamespace", "data"),
    "dittonamespace": ("dittoNamespace", "data"),
    # Domain engineering common synonyms
    "melttemp": ("targetMeltTempC", "data"),
    "melttempc": ("targetMeltTempC", "data"),
    "furnacetemp": ("targetMeltTempC", "data"),
    "furnacetempc": ("targetMeltTempC", "data"),
    "targetmelttemp": ("targetMeltTempC", "data"),
    "targetmelttempc": ("targetMeltTempC", "data"),
    "maxtemp": ("maxTempC", "data"),
    "maxtempc": ("maxTempC", "data"),
    "moltencapacity": ("moltenCapacityKg", "data"),
    "moltencapacitykg": ("moltenCapacityKg", "data"),
    "alloy": ("alloyGrade", "data"),
    "alloygrade": ("alloyGrade", "data"),
    "gauge": ("targetGaugeMm", "data"),
    "gaugemm": ("targetGaugeMm", "data"),
    "targetgauge": ("targetGaugeMm", "data"),
    "targetgaugemm": ("targetGaugeMm", "data"),
    "rollforce": ("rollForceKn", "data"),
    "rollforcekn": ("rollForceKn", "data"),
    # Spatial & Object Property Links
    "section": ("locatedInSection", "object"),
    "bay": ("locatedInSection", "object"),
    "plantbay": ("locatedInSection", "object"),
    "parentbay": ("locatedInSection", "object"),
    "zone": ("locatedInSection", "object"),
    "location": ("locatedInSection", "object"),
    "locatedinsection": ("locatedInSection", "object"),
    "parentsection": ("partOfSection", "object"),
    "partofsection": ("partOfSection", "object"),
    "parentunit": ("partOfUnit", "object"),
    "manufacturingunit": ("partOfUnit", "object"),
    "plant": ("partOfUnit", "object"),
    "partofunit": ("partOfUnit", "object"),
    "site": ("partOfSite", "object"),
    "parentsite": ("partOfSite", "object"),
    "partofsite": ("partOfSite", "object"),
    "industry": ("belongsToIndustry", "object"),
    "belongstoindustry": ("belongsToIndustry", "object"),
    "monitors": ("monitorsAsset", "object"),
    "monitorsasset": ("monitorsAsset", "object"),
    "controls": ("controlsAsset", "object"),
    "controlsasset": ("controlsAsset", "object"),
    "endpoint": ("hasEndpoint", "object"),
    "hasendpoint": ("hasEndpoint", "object"),
    "stores": ("storesMaterial", "object"),
    "storesmaterial": ("storesMaterial", "object"),
    "material": ("storesMaterial", "object"),
    "feeds": ("feedsInto", "object"),
    "feedsinto": ("feedsInto", "object"),
    "twin": ("hasTwinMetadata", "object"),
    "hastwinmetadata": ("hasTwinMetadata", "object"),
}


def _norm_token(text: str) -> str:
    return NON_ALNUM_RE.sub("", text.strip().lower())


@dataclass
class ColumnSuggestion:
    source_column: str
    suggested_target: str | None
    property_kind: str  # "reserved" | "data" | "object" | "unmapped"
    confidence: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MappingPreview:
    source_name: str
    source_format: str
    sheets_or_groups: list[str]
    headers: list[str]
    sample_rows: list[dict[str, Any]]
    suggestions: list[ColumnSuggestion] = field(default_factory=list)
    auto_column_map: dict[str, str] = field(default_factory=dict)
    unmapped_columns: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_name": self.source_name,
            "source_format": self.source_format,
            "sheets_or_groups": self.sheets_or_groups,
            "headers": self.headers,
            "sample_rows": self.sample_rows,
            "suggestions": [s.to_dict() for s in self.suggestions],
            "auto_column_map": self.auto_column_map,
            "unmapped_columns": self.unmapped_columns,
        }


def suggest_column_mapping(
    headers: list[str],
    manager: OntologyManager,
    *,
    min_confidence: float = 0.75,
) -> tuple[list[ColumnSuggestion], dict[str, str], list[str]]:
    """Suggest canonical OWL property / reserved-key mappings for arbitrary column headers."""
    schema = manager.discover_schema()
    data_props = {p["name"]: p for p in schema["data_properties"]}
    obj_props = {p["name"]: p for p in schema["object_properties"]}

    # Build lookup index of normalized names & labels
    norm_to_prop: dict[str, tuple[str, str]] = {}
    label_to_prop: dict[str, tuple[str, str]] = {}
    for pname, info in data_props.items():
        norm_to_prop[_norm_token(pname)] = (pname, "data")
        if info.get("label"):
            label_to_prop[_norm_token(info["label"])] = (pname, "data")
    for pname, info in obj_props.items():
        norm_to_prop[_norm_token(pname)] = (pname, "object")
        if info.get("label"):
            label_to_prop[_norm_token(info["label"])] = (pname, "object")

    suggestions: list[ColumnSuggestion] = []
    auto_map: dict[str, str] = {}
    unmapped: list[str] = []

    for col in headers:
        raw_col = str(col).strip()
        if not raw_col:
            continue
        tok = _norm_token(raw_col)

        # 1. Exact ontology property match
        if raw_col in data_props:
            suggestions.append(ColumnSuggestion(raw_col, raw_col, "data", 1.0, "exact_data_property"))
            continue
        if raw_col in obj_props:
            preferred = CONCRETE_PROPERTY_PREFERENCE.get(raw_col, raw_col)
            if preferred in obj_props and preferred != raw_col:
                suggestions.append(ColumnSuggestion(raw_col, preferred, "object", 0.95, "concrete_subproperty_preference"))
                auto_map[raw_col] = preferred
            else:
                suggestions.append(ColumnSuggestion(raw_col, raw_col, "object", 1.0, "exact_object_property"))
            continue

        # 2. Exact normalized match on ontology property name
        if tok in norm_to_prop:
            target, kind = norm_to_prop[tok]
            if kind == "object" and target in CONCRETE_PROPERTY_PREFERENCE and CONCRETE_PROPERTY_PREFERENCE[target] in obj_props:
                target = CONCRETE_PROPERTY_PREFERENCE[target]
            suggestions.append(ColumnSuggestion(raw_col, target, kind, 0.96, "normalized_property_name"))
            if raw_col != target:
                auto_map[raw_col] = target
            continue

        # 3. Exact normalized match on rdfs:label
        if tok in label_to_prop:
            target, kind = label_to_prop[tok]
            suggestions.append(ColumnSuggestion(raw_col, target, kind, 0.94, "ontology_label_match"))
            if raw_col != target:
                auto_map[raw_col] = target
            continue

        # 4. Universal industrial synonym dictionary (verified against active loaded ontology!)
        if tok in UNIVERSAL_SYNONYMS:
            target, kind = UNIVERSAL_SYNONYMS[tok]
            valid = (
                kind == "reserved"
                or (kind == "data" and target in data_props)
                or (kind == "object" and target in obj_props)
            )
            if valid:
                suggestions.append(ColumnSuggestion(raw_col, target, kind, 0.9, "industrial_synonym"))
                if raw_col != target:
                    auto_map[raw_col] = target
                continue

        # 5. Fuzzy similarity against property names and labels
        best_score = 0.0
        best_target: str | None = None
        best_kind = "unmapped"
        for candidate_tok, (pname, kind) in {**label_to_prop, **norm_to_prop}.items():
            score = SequenceMatcher(None, tok, candidate_tok).ratio()
            if score > best_score:
                best_score = score
                best_target = pname
                best_kind = kind

        if best_target is not None and best_score >= min_confidence:
            rounded = round(best_score, 3)
            suggestions.append(ColumnSuggestion(raw_col, best_target, best_kind, rounded, "fuzzy_match"))
            if raw_col != best_target:
                auto_map[raw_col] = best_target
        else:
            suggestions.append(ColumnSuggestion(raw_col, None, "unmapped", round(best_score, 3), "no_confident_match"))
            unmapped.append(raw_col)

    return suggestions, auto_map, unmapped


def preview_file_mapping(
    source: Path | str | bytes,
    manager: OntologyManager,
    *,
    filename: str | None = None,
    sample_limit: int = 3,
    min_confidence: float = 0.75,
) -> MappingPreview:
    """Inspect headers & sample rows from an `.xlsx`, `.csv`, or `.json` file and suggest OWL mappings."""
    if isinstance(source, (bytes, bytearray)):
        if not filename:
            raise ValueError("`filename` must be provided when previewing raw bytes.")
        name = filename
        raw_bytes = bytes(source)
    else:
        path = Path(source).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        name = filename or path.name
        raw_bytes = path.read_bytes()

    suffix = Path(name).suffix.lower()
    headers: list[str] = []
    sample_rows: list[dict[str, Any]] = []
    groups: list[str] = []

    if suffix in (".xlsx", ".xlsm"):
        fmt = "xlsx"
        wb = load_workbook(filename=BytesIO(raw_bytes), data_only=True, read_only=True)
        try:
            for sname in wb.sheetnames:
                if sname.startswith("_") or sname.lower() in ("readme", "notes", "instructions"):
                    continue
                ws = wb[sname]
                rows_iter = ws.iter_rows(values_only=True)
                hdr = next(rows_iter, None)
                if not hdr:
                    continue
                sheet_headers = [str(h).strip() for h in hdr if h is not None and str(h).strip()]
                if not sheet_headers:
                    continue
                groups.append(sname)
                for h in sheet_headers:
                    if h not in headers:
                        headers.append(h)
                if len(sample_rows) < sample_limit:
                    for r in rows_iter:
                        if r is None or all(c is None or str(c).strip() == "" for c in r):
                            continue
                        row_dict = {
                            str(hdr[i]).strip(): r[i]
                            for i in range(min(len(hdr), len(r)))
                            if hdr[i] is not None and str(hdr[i]).strip()
                        }
                        row_dict["_sheet"] = sname
                        sample_rows.append(row_dict)
                        if len(sample_rows) >= sample_limit:
                            break
        finally:
            wb.close()
    elif suffix == ".csv":
        fmt = "csv"
        groups = ["csv"]
        reader = csv.DictReader(StringIO(raw_bytes.decode("utf-8-sig")))
        headers = [h.strip() for h in (reader.fieldnames or []) if h and h.strip()]
        for row in reader:
            if len(sample_rows) >= sample_limit:
                break
            sample_rows.append(dict(row))
    elif suffix in (".json", ".jsonld"):
        fmt = "json"
        payload = json.loads(raw_bytes.decode("utf-8-sig"))
        rows_to_scan: list[dict[str, Any]] = []
        if isinstance(payload, list):
            groups = ["root"]
            rows_to_scan = [r for r in payload if isinstance(r, dict)]
        elif isinstance(payload, dict):
            if "records" in payload and isinstance(payload["records"], list):
                groups = ["records"]
                rows_to_scan = [r for r in payload["records"] if isinstance(r, dict)]
            else:
                for k, v in payload.items():
                    if isinstance(v, list):
                        groups.append(k)
                        rows_to_scan.extend(r for r in v if isinstance(r, dict))
        for r in rows_to_scan:
            for k in r:
                if k not in headers:
                    headers.append(str(k))
            if len(sample_rows) < sample_limit:
                sample_rows.append(r)
    else:
        raise ValueError(f"Unsupported file extension '{suffix}'. Expected .xlsx, .csv, or .json.")

    suggestions, auto_map, unmapped = suggest_column_mapping(
        headers, manager, min_confidence=min_confidence
    )
    return MappingPreview(
        source_name=name,
        source_format=fmt,
        sheets_or_groups=groups,
        headers=headers,
        sample_rows=sample_rows,
        suggestions=suggestions,
        auto_column_map=auto_map,
        unmapped_columns=unmapped,
    )
