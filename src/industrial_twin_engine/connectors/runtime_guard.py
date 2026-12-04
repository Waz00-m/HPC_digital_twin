"""Runtime SHACL Gate 2 & Operational Rule Guard (`runtime_guard.py` — Stage 5 / Slide 2 Layer 4).

Validates incoming live telemetry readings / Ditto events BEFORE persisting into
SQL/TimescaleDB/GraphDB or surfacing operational alerts on the Frontend:
  1. Physical plausibility check (rejects NaN/Inf, negative weight/load/gauge/power,
     impossible temperatures < -273.15 °C or > 3000 °C).
  2. Closed-world **pySHACL Gate 2** validation against `shapes/runtime_shapes.ttl`
     (validates `dittoThingId`, ISO-8601 `lastReadingAt`, finite `lastNumericValue`,
     allowed `qualityFlag`, and wildcard-free `mqttTopic`).
  3. Evaluates **Stage 4 `constraints.executableRules`** on valid readings to raise
     structured warning/critical operational alerts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import math
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, XSD

from industrial_twin_engine.config import CORE_NAMESPACE, SHAPES_DIR
from industrial_twin_engine.ontology.shacl_validator import SHACLValidator

RUNTIME_SHAPES_PATH: Path = SHAPES_DIR / "runtime_shapes.ttl"
IND = Namespace(CORE_NAMESPACE)

NON_NEGATIVE_METRICS = frozenset({"load", "weight", "weightkg", "gaugemm", "powerkw", "rollforcekn", "flowrate"})
TEMPERATURE_METRICS = frozenset({"temperaturec", "tempc", "melttempc"})


@dataclass
class RuntimeGuardDecision:
    accepted: bool
    shacl_conforms: bool
    plausibility_ok: bool
    rejection_reasons: list[str] = field(default_factory=list)
    shacl_violations: list[dict[str, Any]] = field(default_factory=list)
    rule_alerts: list[dict[str, Any]] = field(default_factory=list)
    normalized_event: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RuntimeTelemetryGuard:
    """Gate 2 validator protecting SQL/TimescaleDB and Frontend from corrupt telemetry."""

    def __init__(self, runtime_shapes_path: Path | str = RUNTIME_SHAPES_PATH) -> None:
        self.validator = SHACLValidator(
            shape_paths=[Path(runtime_shapes_path).resolve()],
            include_core_shapes=False,
        )

    def evaluate(
        self,
        event: dict[str, Any],
        *,
        twin_spec: dict[str, Any] | None = None,
    ) -> RuntimeGuardDecision:
        """Validate a live telemetry event through Gate 2 (SHACL + plausibility + Stage 4 rules)."""
        thing_id = str(event.get("thingId") or "").strip()
        metric = str(event.get("metric") or "value").strip()
        raw_value = event.get("value")
        unit = event.get("unit")
        timestamp = str(event.get("timestamp") or datetime.now(timezone.utc).isoformat()).strip()
        quality_flag = str(event.get("qualityFlag") or "valid").strip()
        mqtt_topic = event.get("mqttTopic")
        entity_name = event.get("entityName") or ((twin_spec or {}).get("name"))

        rejection_reasons: list[str] = []
        numeric_value: float | None = None

        # 1. Numeric finiteness & physical plausibility check
        if isinstance(raw_value, bool) or raw_value is None:
            rejection_reasons.append(f"Metric '{metric}' value must be a finite number (got {raw_value!r}).")
        else:
            try:
                parsed = float(raw_value)
                if not math.isfinite(parsed):
                    rejection_reasons.append(f"Metric '{metric}' value is non-finite ({raw_value!r}).")
                else:
                    numeric_value = parsed
            except (TypeError, ValueError):
                rejection_reasons.append(f"Metric '{metric}' value cannot be parsed as float ({raw_value!r}).")

        metric_low = metric.lower()
        if numeric_value is not None:
            if metric_low in NON_NEGATIVE_METRICS and numeric_value < 0:
                rejection_reasons.append(
                    f"Physical plausibility violation: '{metric}' cannot be negative (got {numeric_value})."
                )
            if metric_low in TEMPERATURE_METRICS and (numeric_value < -273.15 or numeric_value > 3000.0):
                rejection_reasons.append(
                    f"Physical plausibility violation: '{metric}'={numeric_value} °C is outside [-273.15, 3000] °C."
                )

        plausibility_ok = len(rejection_reasons) == 0

        # 2. Build small RDF graph for the TelemetryEvent & run pySHACL Gate 2
        g = Graph()
        g.bind("ind", IND)
        evt_uri = URIRef("http://industrial-twin.org/runtime/event#current")
        g.add((evt_uri, RDF.type, IND.TelemetryEvent))
        if thing_id:
            g.add((evt_uri, IND.dittoThingId, Literal(thing_id, datatype=XSD.string)))
        if timestamp:
            g.add((evt_uri, IND.lastReadingAt, Literal(timestamp, datatype=XSD.string)))
        if numeric_value is not None:
            g.add((evt_uri, IND.lastNumericValue, Literal(numeric_value, datatype=XSD.double)))
        if quality_flag:
            g.add((evt_uri, IND.qualityFlag, Literal(quality_flag, datatype=XSD.string)))
        if mqtt_topic is not None and str(mqtt_topic).strip() != "":
            g.add((evt_uri, IND.mqttTopic, Literal(str(mqtt_topic).strip(), datatype=XSD.string)))

        shacl_report = self.validator.validate_graph(g, inference="none")
        if not shacl_report.conforms:
            for v in shacl_report.violations:
                rejection_reasons.append(f"SHACL Gate 2: {v.message}")

        accepted = plausibility_ok and shacl_report.conforms

        # 3. Evaluate Stage 4 executable constraint rules on accepted telemetry
        rule_alerts: list[dict[str, Any]] = []
        if accepted and numeric_value is not None and twin_spec is not None:
            rules = (twin_spec.get("constraints") or {}).get("executableRules") or []
            for rule in rules:
                rmetric = str(rule.get("metric") or "").lower()
                if rmetric != metric_low and rmetric != "value":
                    continue
                crit_at = rule.get("criticalAt")
                warn_at = rule.get("warningAt")
                min_safe = rule.get("minSafe")
                max_safe = rule.get("maxSafe")

                if crit_at is not None and numeric_value >= float(crit_at):
                    rule_alerts.append(
                        {
                            "ruleId": rule.get("ruleId"),
                            "metric": metric,
                            "severity": "critical",
                            "value": numeric_value,
                            "threshold": float(crit_at),
                            "message": f"{metric}={numeric_value} breached critical threshold >= {crit_at}",
                        }
                    )
                elif warn_at is not None and numeric_value >= float(warn_at):
                    rule_alerts.append(
                        {
                            "ruleId": rule.get("ruleId"),
                            "metric": metric,
                            "severity": "warning",
                            "value": numeric_value,
                            "threshold": float(warn_at),
                            "message": f"{metric}={numeric_value} breached warning threshold >= {warn_at}",
                        }
                    )

                if min_safe is not None and numeric_value < float(min_safe):
                    rule_alerts.append(
                        {
                            "ruleId": rule.get("ruleId"),
                            "metric": metric,
                            "severity": "warning",
                            "value": numeric_value,
                            "threshold": float(min_safe),
                            "message": f"{metric}={numeric_value} fell below min safe bound {min_safe}",
                        }
                    )
                if max_safe is not None and numeric_value > float(max_safe):
                    rule_alerts.append(
                        {
                            "ruleId": rule.get("ruleId"),
                            "metric": metric,
                            "severity": "warning",
                            "value": numeric_value,
                            "threshold": float(max_safe),
                            "message": f"{metric}={numeric_value} exceeded max safe bound {max_safe}",
                        }
                    )

        normalized_event = {
            "thingId": thing_id,
            "entityName": entity_name,
            "metric": metric,
            "value": numeric_value,
            "unit": unit,
            "timestamp": timestamp,
            "qualityFlag": quality_flag,
            "mqttTopic": mqtt_topic,
            "alertActive": len(rule_alerts) > 0,
            "source": str(event.get("source") or "runtime_mqtt"),
        }

        return RuntimeGuardDecision(
            accepted=accepted,
            shacl_conforms=shacl_report.conforms,
            plausibility_ok=plausibility_ok,
            rejection_reasons=rejection_reasons,
            shacl_violations=[v.to_dict() for v in shacl_report.violations],
            rule_alerts=rule_alerts,
            normalized_event=normalized_event,
        )
