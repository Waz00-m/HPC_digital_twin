"""Stream generated fleet identities; never label template copies as physical bins."""
import hashlib
import importlib.util
import json
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .store import canonical

IRI = "https://smartbin.example/ontology/fleet"


def base_bins(profile, base_owl=None):
    if base_owl is None:
        return [{"source_bin_id": "template-bin-" + str(i + 1).zfill(3), "source_warehouse_id": "template",
                 "capacityKg": profile["capacity_kg"], "alertThresholdPercent": profile["alert_percent"]}
                for i in range(profile["bins_per_warehouse"])]
    path = Path(__file__).resolve().parents[2] / "ontology/import_ontology.py"
    spec = importlib.util.spec_from_file_location("smartbin_base_owl", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    things = module.parse_ontology(base_owl)
    warehouses = [t for t in things if t["attributes"]["type"] == "Warehouse"]
    bins = [t["attributes"] for t in things if t["attributes"]["type"] == "SmartBin"]
    if len(warehouses) != 1 or len(bins) != profile["bins_per_warehouse"]:
        raise ValueError("Base OWL must define one warehouse and exactly " + str(profile["bins_per_warehouse"]) + " bins.")
    return [{"source_bin_id": b["binId"], "source_warehouse_id": b["warehouseId"], "capacityKg": b["capacityKg"],
             "alertThresholdPercent": b["alertThresholdPercent"]} for b in bins]


def iter_fleet(profile, templates):
    for warehouse in range(1, profile["warehouses"] + 1):
        wid = "wh-" + str(warehouse).zfill(3)
        yield {"thingId": "smartbin-scale:" + wid,
               "attributes": {"type": "Warehouse", "warehouseId": wid, "isSynthetic": True}}
        for index, base in enumerate(templates, 1):
            bid = wid + "-bin-" + str(index).zfill(3)
            yield {"thingId": "smartbin-scale:" + bid, "attributes": {"type": "SmartBin", "binId": bid,
                "warehouseId": wid, "warehouseThingId": "smartbin-scale:" + wid,
                "capacityKg": base["capacityKg"], "alertThresholdPercent": base["alertThresholdPercent"],
                "mqttTopic": "smartbin/" + wid + "/" + bid + "/weight", "isSynthetic": True,
                "sourceBinId": base["source_bin_id"], "sourceWarehouseId": base["source_warehouse_id"]}}


def write_fleet(profile, directory, base_owl=None):
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    for name in ("fleet.jsonl", "fleet.owl", "fleet-manifest.json"):
        if (directory / name).exists():
            raise ValueError("Fleet output already exists; choose a new directory: " + str(directory))
    templates = base_bins(profile, base_owl)
    digest = hashlib.sha256(); count = 0
    with (directory / "fleet.jsonl").open("w", encoding="utf-8", newline="\n") as out, (directory / "fleet.owl").open("w", encoding="utf-8", newline="\n") as owl:
        owl.write('<?xml version="1.0"?>\n<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#" xmlns:owl="http://www.w3.org/2002/07/owl#" xmlns:xsd="http://www.w3.org/2001/XMLSchema#" xmlns:s="' + IRI + '#" xml:base="' + IRI + '">\n')
        owl.write('<owl:Ontology rdf:about="' + IRI + '"><rdfs:comment>Generated synthetic warehouse copies for development and load planning</rdfs:comment></owl:Ontology>\n')
        for cls in ("Warehouse", "SmartBin"):
            owl.write('<owl:Class rdf:about="#' + cls + '"/>\n')
        owl.write('<owl:ObjectProperty rdf:about="#locatedIn"><rdfs:domain rdf:resource="#SmartBin"/><rdfs:range rdf:resource="#Warehouse"/></owl:ObjectProperty>\n')
        for prop, datatype in (("warehouseId", "string"), ("binId", "string"), ("mqttTopic", "string"), ("capacityKg", "decimal"), ("alertThresholdPercent", "decimal"), ("isSynthetic", "boolean"), ("sourceBinId", "string"), ("sourceWarehouseId", "string")):
            owl.write('<owl:DatatypeProperty rdf:about="#' + prop + '"><rdfs:range rdf:resource="http://www.w3.org/2001/XMLSchema#' + datatype + '"/></owl:DatatypeProperty>\n')
        for item in iter_fleet(profile, templates):
            line = canonical(item) + "\n"; out.write(line); digest.update(line.encode()); count += 1
            attrs = item["attributes"]; identity = item["thingId"].split(":", 1)[1]
            owl.write('<owl:NamedIndividual rdf:about=' + quoteattr("#" + identity) + '><rdf:type rdf:resource="#' + attrs["type"] + '"/>')
            for key in ("warehouseId", "binId", "capacityKg", "alertThresholdPercent", "mqttTopic", "isSynthetic", "sourceBinId", "sourceWarehouseId"):
                if key in attrs and attrs[key] is not None:
                    value = str(attrs[key]).lower() if isinstance(attrs[key], bool) else str(attrs[key])
                    datatype = "boolean" if isinstance(attrs[key], bool) else "decimal" if key in ("capacityKg", "alertThresholdPercent") else "string"
                    owl.write('<s:' + key + ' rdf:datatype="http://www.w3.org/2001/XMLSchema#' + datatype + '">' + escape(value) + '</s:' + key + '>')
            if attrs["type"] == "SmartBin":
                owl.write('<s:locatedIn rdf:resource="#' + attrs["warehouseId"] + '"/>')
            owl.write('</owl:NamedIndividual>\n')
        owl.write('</rdf:RDF>\n')
    manifest = {"kind": "synthetic-fleet", "things": count, "warehouses": profile["warehouses"],
                "bins": profile["warehouses"] * len(templates), "fleet_sha256": digest.hexdigest(),
                "base_owl": str(Path(base_owl).resolve()) if base_owl else None,
                "warning": "All generated copies are synthetic, including the first warehouse. This does not provision or publish to Ditto."}
    (directory / "fleet-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
