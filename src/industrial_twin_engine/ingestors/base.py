"""Schema-guided universal record normalization for Excel, CSV, and JSON ingestors.

Maps flat or nested plant data records onto ANY loaded Layer 1 + Layer 2A ontology
using `OntologyManager`'s discovered DataProperties and ObjectProperties — with zero
hardcoded industry column names.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from industrial_twin_engine.ontology.manager import OntologyManager

RESERVED_CLASS_KEYS = ("class", "class_name", "owl_class", "type", "owlClass")
RESERVED_NAME_KEYS = ("name", "individual_name", "individual", "id")
RESERVED_EXTRA_CLASS_KEYS = ("extra_classes", "extraClasses")
SAFE_INDIVIDUAL_CLEAN_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def sanitize_individual_name(raw: str) -> str:
    """Convert a human/business ID into a valid OWL individual local name."""
    cleaned = SAFE_INDIVIDUAL_CLEAN_RE.sub("_", str(raw).strip()).strip("_")
    if not cleaned:
        raise ValueError(f"Cannot derive valid OWL individual name from {raw!r}.")
    if not (cleaned[0].isalpha() or cleaned[0] == "_"):
        cleaned = f"ind_{cleaned}"
    return cleaned


def _split_multi_value(value: Any) -> list[str] | str:
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if v is not None and str(v).strip() != ""]
    text = str(value).strip()
    if ";" in text:
        return [part.strip() for part in text.split(";") if part.strip()]
    if "|" in text:
        return [part.strip() for part in text.split("|") if part.strip()]
    return text


def _pick_first(row: dict[str, Any], candidates: tuple[str, ...]) -> tuple[str | None, Any]:
    lower_map = {str(k).strip().lower(): k for k in row}
    for cand in candidates:
        if cand in row and row[cand] is not None and str(row[cand]).strip() != "":
            return cand, row[cand]
        low = cand.lower()
        if low in lower_map:
            orig_key = lower_map[low]
            val = row[orig_key]
            if val is not None and str(val).strip() != "":
                return orig_key, val
    return None, None


@dataclass
class NormalizedDataset:
    """Normalized Layer 2B batch ready for `OntologyManager.instantiate_batch()`."""

    source_format: str
    source_name: str
    records: list[dict[str, Any]] = field(default_factory=list)
    unmapped_columns: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def normalize_flat_rows(
    rows: list[dict[str, Any]],
    manager: OntologyManager,
    *,
    source_format: str,
    source_name: str,
    default_class: str | None = None,
    column_map: dict[str, str] | None = None,
) -> NormalizedDataset:
    """Classify flat spreadsheet/CSV/JSON rows into OntologyManager batch records using discovered schema."""
    schema = manager.discover_schema()
    obj_prop_names = {p["name"] for p in schema["object_properties"]}
    data_prop_names = {p["name"] for p in schema["data_properties"]}
    obj_prop_lower = {n.lower(): n for n in obj_prop_names}
    data_prop_lower = {n.lower(): n for n in data_prop_names}
    class_lower = {c["name"].lower(): c["name"] for c in schema["classes"]}

    col_map = {str(k).strip(): str(v).strip() for k, v in (column_map or {}).items()}
    unmapped: set[str] = set()
    warnings: list[str] = []
    records: list[dict[str, Any]] = []

    for row_idx, raw_row in enumerate(rows):
        if not raw_row or all(v is None or str(v).strip() == "" for v in raw_row.values()):
            continue

        # Apply explicit user column mapping first
        mapped_row: dict[str, Any] = {}
        for k, v in raw_row.items():
            if k is None:
                continue
            key_str = str(k).strip()
            if not key_str:
                continue
            target_key = col_map.get(key_str, key_str)
            mapped_row[target_key] = v

        # Already structured OntologyManager record? Keep directly!
        if "data_properties" in mapped_row or "object_properties" in mapped_row:
            cls_k, cls_val = _pick_first(mapped_row, RESERVED_CLASS_KEYS)
            name_k, name_val = _pick_first(mapped_row, RESERVED_NAME_KEYS)
            resolved_cls = str(cls_val).strip() if cls_val else default_class
            if not resolved_cls:
                warnings.append(f"Row {row_idx}: skipped because no OWL class was provided.")
                continue
            resolved_cls = class_lower.get(resolved_cls.lower(), resolved_cls)
            if not name_val:
                dp = mapped_row.get("data_properties") or {}
                name_val = dp.get("entityId") or dp.get("batchCode")
            if not name_val:
                warnings.append(f"Row {row_idx}: skipped because no individual name or entityId was provided.")
                continue
            records.append(
                {
                    "class": resolved_cls,
                    "name": sanitize_individual_name(str(name_val)),
                    "extra_classes": list(mapped_row.get("extra_classes") or []),
                    "data_properties": dict(mapped_row.get("data_properties") or {}),
                    "object_properties": dict(mapped_row.get("object_properties") or {}),
                }
            )
            continue

        # Flat row: resolve class, individual name, extra classes, data properties, object properties
        cls_key, cls_val = _pick_first(mapped_row, RESERVED_CLASS_KEYS)
        name_key, name_val = _pick_first(mapped_row, RESERVED_NAME_KEYS)
        extra_key, extra_val = _pick_first(mapped_row, RESERVED_EXTRA_CLASS_KEYS)

        resolved_cls = str(cls_val).strip() if cls_val else default_class
        if not resolved_cls:
            warnings.append(f"Row {row_idx}: skipped because no class/type column or default_class was found.")
            continue
        resolved_cls = class_lower.get(resolved_cls.lower(), resolved_cls)

        if not name_val:
            # Fallback to entityId or batchCode column if no explicit name column exists
            _, fallback_id = _pick_first(mapped_row, ("entityId", "batchCode", "dittoThingId"))
            name_val = fallback_id
        if not name_val:
            warnings.append(f"Row {row_idx}: skipped because no name or entityId column was found.")
            continue

        ind_name = sanitize_individual_name(str(name_val))
        extra_classes: list[str] = []
        if extra_val is not None:
            raw_extras = _split_multi_value(extra_val)
            extra_list = raw_extras if isinstance(raw_extras, list) else [raw_extras]
            extra_classes = [class_lower.get(e.lower(), e) for e in extra_list if e]

        reserved_used = {k for k in (cls_key, name_key, extra_key) if k is not None}
        data_props: dict[str, Any] = {}
        obj_props: dict[str, Any] = {}

        for key, val in mapped_row.items():
            if key in reserved_used or val is None or str(val).strip() == "":
                continue
            low = key.lower()
            if key in obj_prop_names or low in obj_prop_lower:
                canonical = obj_prop_lower[low]
                split_val = _split_multi_value(val)
                if isinstance(split_val, list):
                    obj_props[canonical] = [sanitize_individual_name(x) for x in split_val]
                else:
                    obj_props[canonical] = sanitize_individual_name(split_val)
            elif key in data_prop_names or low in data_prop_lower:
                canonical = data_prop_lower[low]
                data_props[canonical] = val
            else:
                unmapped.add(key)

        records.append(
            {
                "class": resolved_cls,
                "name": ind_name,
                "extra_classes": extra_classes,
                "data_properties": data_props,
                "object_properties": obj_props,
            }
        )

    return NormalizedDataset(
        source_format=source_format,
        source_name=source_name,
        records=records,
        unmapped_columns=sorted(unmapped),
        warnings=warnings,
    )
