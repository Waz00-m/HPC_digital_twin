"""OntologyManager: complete owlready2 facade for Layer 1 (Core), Layer 2A (Domain), and Layer 2B (Instantiation).

Matches the central hub of the architecture:
    industrial_ontology.owl (Layer 1)
        + Layer 2A Domain Classes, Relationships, Restrictions & SWRL Rules
        + Layer 2B Plant Data (Two-Pass Batch Instantiation)
        --> OntologyManager (owlready2, isolated World)
        --> Reasoning (HermiT / Pellet)
        --> Aluminium.owl + .ttl + .jsonld + pySHACL Gate 1

Each OntologyManager runs inside its own isolated ``owlready2.World()`` so
switching industries or handling concurrent API requests never leaks state.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
import types
from typing import Any

from owlready2 import (
    AllDisjoint,
    DataProperty,
    FunctionalProperty,
    Imp,
    InverseFunctionalProperty,
    IrreflexiveProperty,
    ObjectProperty,
    ReflexiveProperty,
    Restriction,
    SymmetricProperty,
    Thing,
    TransitiveProperty,
    World,
)
from rdflib import Graph

from industrial_twin_engine.config import CORE_ONTOLOGY_OWL_PATH, ReasonerConfig
from industrial_twin_engine.ontology.rdf_bridge import RDFBridge
from industrial_twin_engine.ontology.reasoner import ReasoningReport, run_reasoning
from industrial_twin_engine.ontology.shacl_validator import SHACLValidator, ValidationReport

SAFE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")


def _local_name(entity: Any) -> str:
    if hasattr(entity, "name") and entity.name:
        return str(entity.name)
    text = str(entity)
    idx = max(text.rfind("#"), text.rfind("/"))
    return text[idx + 1 :] if idx >= 0 else text


def _first_annotation(entity: Any, attr: str) -> str:
    vals = getattr(entity, attr, None)
    if vals:
        return str(vals[0])
    return ""


def _range_name(item: Any) -> str:
    if isinstance(item, type) and item in (str, int, float, bool):
        return {
            str: "xsd:string",
            int: "xsd:integer",
            float: "xsd:double",
            bool: "xsd:boolean",
        }[item]
    return _local_name(item)


def _python_type_from_xsd(dtype: str) -> type:
    key = dtype.strip().lower().removeprefix("xsd:")
    mapping: dict[str, type] = {
        "string": str,
        "str": str,
        "float": float,
        "double": float,
        "decimal": float,
        "int": int,
        "integer": int,
        "bool": bool,
        "boolean": bool,
    }
    if key not in mapping:
        raise ValueError(f"Unsupported datatype '{dtype}'. Expected one of: {sorted(mapping)}.")
    return mapping[key]


def _coerce_literal(value: Any, expected_ranges: list[Any]) -> Any:
    if not expected_ranges:
        return value
    target = expected_ranges[0]
    if target is bool:
        if isinstance(value, bool):
            return value
        low = str(value).strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
        raise ValueError(f"Cannot coerce {value!r} to boolean.")
    if target is int:
        return int(value)
    if target is float:
        return float(value)
    if target is str:
        return str(value)
    return value


def _describe_restriction(expr: Any) -> dict[str, Any]:
    """Serialize an owlready2 Restriction object into a JSON-friendly constraint dict."""
    prop_name = _local_name(expr.property) if hasattr(expr, "property") else str(expr)
    kind_map = {
        24: "some",
        25: "only",
        26: "exactly",
        27: "min",
        28: "max",
        29: "value",
    }
    kind = kind_map.get(getattr(expr, "type", -1), str(getattr(expr, "type", "restriction")))
    val = getattr(expr, "value", None)
    card = getattr(expr, "cardinality", None)
    return {
        "property": prop_name,
        "kind": kind,
        "target": _range_name(val) if val is not None else None,
        "cardinality": card,
        "expression": str(expr),
    }


@dataclass
class DiscoveredClass:
    name: str
    iri: str
    label: str
    comment: str
    parents: list[str]
    children: list[str]
    is_defined: bool
    equivalent_expressions: list[str] = field(default_factory=list)
    restrictions: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DiscoveredProperty:
    name: str
    iri: str
    kind: str  # "object" | "data"
    label: str
    comment: str
    domain: list[str]
    range: list[str]
    characteristics: list[str] = field(default_factory=list)
    inverse_of: str | None = None
    super_properties: list[str] = field(default_factory=list)


@dataclass
class BatchInstantiationReport:
    created_count: int
    updated_count: int
    total_records: int
    object_links_created: int
    individual_names: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return len(self.errors) == 0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["success"] = self.success
        return data


class OntologyManager:
    """Central owlready2 engine for loading Layer 1, authoring Layer 2A, instantiating Layer 2B,
    running HermiT/Pellet reasoning, exporting RDF (.owl/.ttl/.jsonld), and running pySHACL Gate 1.
    """

    def _load_local_owl(self, path: Path) -> Any:
        """Load a local OWL file cross-platform (avoids Windows file:///C:/ quirk in owlready2)."""
        resolved = path.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"OWL file not found: {resolved}")
        with resolved.open("rb") as fh:
            return self.world.get_ontology(f"file://{resolved}").load(fileobj=fh, only_local=True)

    def __init__(self, core_owl_path: Path | str = CORE_ONTOLOGY_OWL_PATH) -> None:
        self.world = World()
        self.core_owl_path = Path(core_owl_path).resolve()
        if not self.core_owl_path.is_file():
            raise FileNotFoundError(
                f"Layer 1 universal ontology not found at {self.core_owl_path}. "
                "Run `python -m industrial_twin_engine.ontology.builder` first."
            )
        self.core_onto = self._load_local_owl(self.core_owl_path)
        self.domain_onto: Any | None = None
        self.instance_onto: Any | None = None
        self.last_reasoning_report: ReasoningReport | None = None

    # -------------------------------------------------------------------------
    # Loading & Creating Layer 2A (Domain) and Layer 2B (Instance) Ontologies
    # -------------------------------------------------------------------------
    def load_domain_ontology(self, domain_owl_path: Path | str) -> Any:
        """Load an existing Layer 2A domain ontology (e.g., aluminium_schema.owl) on top of Layer 1."""
        path = Path(domain_owl_path).resolve()
        self.domain_onto = self._load_local_owl(path)
        if self.core_onto not in self.domain_onto.imported_ontologies:
            self.domain_onto.imported_ontologies.append(self.core_onto)
        return self.domain_onto

    def create_domain_ontology(
        self,
        iri: str,
        *,
        label: str = "",
        comment: str = "",
        version: str = "1.0.0",
    ) -> Any:
        """Create a new Layer 2A industry domain ontology importing frozen Layer 1."""
        self.domain_onto = self.world.get_ontology(iri)
        self.domain_onto.imported_ontologies.append(self.core_onto)
        if label:
            self.domain_onto.metadata.label.append(label)
        if comment:
            self.domain_onto.metadata.comment.append(comment)
        if version:
            self.domain_onto.metadata.versionInfo.append(version)
        return self.domain_onto

    def load_instance_ontology(self, instance_owl_path: Path | str) -> Any:
        """Load an existing Layer 2B instantiated ontology (e.g., Aluminium.owl)."""
        path = Path(instance_owl_path).resolve()
        self.instance_onto = self._load_local_owl(path)
        base_schema = self.domain_onto or self.core_onto
        if base_schema not in self.instance_onto.imported_ontologies:
            self.instance_onto.imported_ontologies.append(base_schema)
        return self.instance_onto

    def create_instance_ontology(
        self,
        iri: str,
        *,
        label: str = "",
        comment: str = "",
        version: str = "1.0.0",
    ) -> Any:
        """Create a Layer 2B plant instance ontology importing the active schema (Layer 2A + Layer 1)."""
        self.instance_onto = self.world.get_ontology(iri)
        base_schema = self.domain_onto or self.core_onto
        self.instance_onto.imported_ontologies.append(base_schema)
        if self.domain_onto is not None and self.core_onto not in self.instance_onto.imported_ontologies:
            self.instance_onto.imported_ontologies.append(self.core_onto)
        if label:
            self.instance_onto.metadata.label.append(label)
        if comment:
            self.instance_onto.metadata.comment.append(comment)
        if version:
            self.instance_onto.metadata.versionInfo.append(version)
        return self.instance_onto

    @property
    def active_schema_onto(self) -> Any:
        return self.domain_onto or self.core_onto

    @property
    def active_instance_onto(self) -> Any:
        return self.instance_onto or self.domain_onto or self.core_onto

    @property
    def loaded_ontologies(self) -> list[Any]:
        ontos = [self.core_onto]
        if self.domain_onto is not None and self.domain_onto not in ontos:
            ontos.append(self.domain_onto)
        if self.instance_onto is not None and self.instance_onto not in ontos:
            ontos.append(self.instance_onto)
        return ontos

    # -------------------------------------------------------------------------
    # Entity Lookup Helpers
    # -------------------------------------------------------------------------
    def get_class(self, name: str) -> Any:
        """Resolve an OWL class by short name across loaded ontologies."""
        for onto in reversed(self.loaded_ontologies):
            cls = onto[name]
            if cls is not None:
                return cls
        found = self.world.search_one(iri=f"*#{name}") or self.world.search_one(iri=f"*/{name}")
        if found is not None:
            return found
        raise KeyError(f"OWL class '{name}' not found in loaded ontologies.")

    def get_property(self, name: str) -> Any:
        """Resolve an OWL ObjectProperty or DataProperty by short name."""
        for onto in reversed(self.loaded_ontologies):
            prop = onto[name]
            if prop is not None:
                return prop
        found = self.world.search_one(iri=f"*#{name}") or self.world.search_one(iri=f"*/{name}")
        if found is not None:
            return found
        raise KeyError(f"OWL property '{name}' not found in loaded ontologies.")

    def get_individual(self, name: str) -> Any | None:
        """Resolve a NamedIndividual by short name (or None if not yet created)."""
        for onto in reversed(self.loaded_ontologies):
            ind = onto[name]
            if ind is not None and not isinstance(ind, type):
                return ind
        return None

    # -------------------------------------------------------------------------
    # Schema, Constraint, Rule & Individual Discovery (Powers UI, API & Ingestors)
    # -------------------------------------------------------------------------
    def discover_rules(self) -> list[dict[str, Any]]:
        """Discover all SWRL rules (owlready2 Imp) loaded across Layer 1 & Layer 2A."""
        rules: list[dict[str, Any]] = []
        seen: set[str] = set()
        for onto in self.loaded_ontologies:
            for rule in onto.rules():
                text = str(rule)
                if text in seen:
                    continue
                seen.add(text)
                rules.append(
                    {
                        "name": getattr(rule, "name", "") or _first_annotation(rule, "label"),
                        "label": _first_annotation(rule, "label"),
                        "comment": _first_annotation(rule, "comment"),
                        "expression": text,
                        "body": [str(atom) for atom in getattr(rule, "body", [])],
                        "head": [str(atom) for atom in getattr(rule, "head", [])],
                    }
                )
        return rules

    def discover_schema(self) -> dict[str, Any]:
        """Discover all classes, hierarchy, object/data properties, restrictions, disjoints, and SWRL rules."""
        classes_by_iri: dict[str, Any] = {}
        obj_props_by_iri: dict[str, Any] = {}
        data_props_by_iri: dict[str, Any] = {}

        for onto in self.loaded_ontologies:
            for cls in onto.classes():
                classes_by_iri[cls.iri] = cls
            for prop in onto.object_properties():
                obj_props_by_iri[prop.iri] = prop
            for prop in onto.data_properties():
                data_props_by_iri[prop.iri] = prop

        children_map: dict[str, list[str]] = {cls.name: [] for cls in classes_by_iri.values()}
        for cls in classes_by_iri.values():
            for parent in cls.is_a:
                if isinstance(parent, type) and parent is not Thing and hasattr(parent, "name"):
                    if parent.name in children_map and cls.name not in children_map[parent.name]:
                        children_map[parent.name].append(cls.name)

        discovered_classes: list[dict[str, Any]] = []
        all_restrictions: list[dict[str, Any]] = []
        for cls in sorted(classes_by_iri.values(), key=lambda c: c.name):
            parents = [
                p.name
                for p in cls.is_a
                if isinstance(p, type) and p is not Thing and hasattr(p, "name")
            ]
            restrictions = [
                _describe_restriction(expr)
                for expr in cls.is_a
                if isinstance(expr, Restriction)
            ]
            for r in restrictions:
                all_restrictions.append({"class": cls.name, **r})

            eq_exprs = [str(expr) for expr in getattr(cls, "equivalent_to", [])]
            discovered_classes.append(
                asdict(
                    DiscoveredClass(
                        name=cls.name,
                        iri=cls.iri,
                        label=_first_annotation(cls, "label") or cls.name,
                        comment=_first_annotation(cls, "comment"),
                        parents=sorted(parents),
                        children=sorted(children_map.get(cls.name, [])),
                        is_defined=bool(eq_exprs),
                        equivalent_expressions=eq_exprs,
                        restrictions=restrictions,
                    )
                )
            )

        discovered_obj_props: list[dict[str, Any]] = []
        for prop in sorted(obj_props_by_iri.values(), key=lambda p: p.name):
            chars: list[str] = []
            for marker, cname in (
                (TransitiveProperty, "Transitive"),
                (SymmetricProperty, "Symmetric"),
                (FunctionalProperty, "Functional"),
                (InverseFunctionalProperty, "InverseFunctional"),
                (ReflexiveProperty, "Reflexive"),
                (IrreflexiveProperty, "Irreflexive"),
            ):
                if issubclass(prop, marker):
                    chars.append(cname)
            inv = getattr(prop, "inverse_property", None)
            supers = [
                p.name
                for p in prop.is_a
                if isinstance(p, type)
                and p is not ObjectProperty
                and issubclass(p, ObjectProperty)
                and hasattr(p, "name")
            ]
            discovered_obj_props.append(
                asdict(
                    DiscoveredProperty(
                        name=prop.name,
                        iri=prop.iri,
                        kind="object",
                        label=_first_annotation(prop, "label") or prop.name,
                        comment=_first_annotation(prop, "comment"),
                        domain=[_local_name(d) for d in prop.domain],
                        range=[_local_name(r) for r in prop.range],
                        characteristics=chars,
                        inverse_of=inv.name if inv is not None else None,
                        super_properties=sorted(supers),
                    )
                )
            )

        discovered_data_props: list[dict[str, Any]] = []
        for prop in sorted(data_props_by_iri.values(), key=lambda p: p.name):
            chars = ["Functional"] if issubclass(prop, FunctionalProperty) else []
            discovered_data_props.append(
                asdict(
                    DiscoveredProperty(
                        name=prop.name,
                        iri=prop.iri,
                        kind="data",
                        label=_first_annotation(prop, "label") or prop.name,
                        comment=_first_annotation(prop, "comment"),
                        domain=[_local_name(d) for d in prop.domain],
                        range=[_range_name(r) for r in prop.range],
                        characteristics=chars,
                    )
                )
            )

        disjoint_groups: list[list[str]] = []
        seen_disjoint: set[tuple[str, ...]] = set()
        for onto in self.loaded_ontologies:
            for d in onto.disjoint_classes():
                members = tuple(sorted(_local_name(e) for e in d.entities))
                if len(members) > 1 and members not in seen_disjoint:
                    seen_disjoint.add(members)
                    disjoint_groups.append(list(members))

        rules = self.discover_rules()

        return {
            "ontologies": [o.base_iri for o in self.loaded_ontologies],
            "summary": {
                "class_count": len(discovered_classes),
                "object_property_count": len(discovered_obj_props),
                "data_property_count": len(discovered_data_props),
                "restriction_count": len(all_restrictions),
                "disjoint_group_count": len(disjoint_groups),
                "swrl_rule_count": len(rules),
            },
            "classes": discovered_classes,
            "object_properties": discovered_obj_props,
            "data_properties": discovered_data_props,
            "restrictions": all_restrictions,
            "disjoint_groups": disjoint_groups,
            "rules": rules,
        }

    def get_class_hierarchy_tree(self) -> list[dict[str, Any]]:
        """Return a nested JSON class hierarchy tree ready for Protégé-style UI rendering."""
        schema = self.discover_schema()
        by_name = {c["name"]: c for c in schema["classes"]}
        roots = [c["name"] for c in schema["classes"] if not c["parents"]]

        def _build_node(name: str, visited: set[str]) -> dict[str, Any]:
            info = by_name[name]
            next_visited = visited | {name}
            children_nodes = [
                _build_node(ch, next_visited)
                for ch in info["children"]
                if ch in by_name and ch not in next_visited
            ]
            return {
                "name": info["name"],
                "label": info["label"],
                "iri": info["iri"],
                "is_defined": info["is_defined"],
                "children": children_nodes,
            }

        return [_build_node(r, set()) for r in sorted(roots)]

    def discover_class_profile(self, class_name: str) -> dict[str, Any]:
        """Return every inherited and direct property, restriction, and disjoint group for a class.

        Powers dynamic Frontend forms and schema-guided Excel/JSON column mapping in Layer 2B.
        """
        cls = self.get_class(class_name)
        ancestors = {a.name for a in cls.ancestors() if isinstance(a, type) and a is not Thing and hasattr(a, "name")}
        schema = self.discover_schema()
        cls_info = next(c for c in schema["classes"] if c["name"] == cls.name)

        applicable_data_props = [
            p
            for p in schema["data_properties"]
            if not p["domain"] or bool(set(p["domain"]) & ancestors)
        ]
        applicable_obj_props = [
            p
            for p in schema["object_properties"]
            if not p["domain"] or bool(set(p["domain"]) & ancestors)
        ]
        applicable_restrictions = [
            r for r in schema["restrictions"] if r["class"] in ancestors
        ]
        disjoint_with = sorted(
            {
                member
                for grp in schema["disjoint_groups"]
                if bool(set(grp) & ancestors)
                for member in grp
                if member not in ancestors
            }
        )

        return {
            "class": cls_info,
            "ancestors": sorted(ancestors),
            "data_properties": applicable_data_props,
            "object_properties": applicable_obj_props,
            "restrictions": applicable_restrictions,
            "disjoint_with": disjoint_with,
        }

    def discover_individuals(self, class_name: str | None = None) -> list[dict[str, Any]]:
        """List instantiated NamedIndividuals (optionally filtered by class/subclass)."""
        target_cls = self.get_class(class_name) if class_name else None
        items: list[dict[str, Any]] = []

        for ind in sorted(self.world.individuals(), key=lambda i: i.name):
            if target_cls is not None and not isinstance(ind, target_cls):
                continue

            asserted = sorted(
                c.name for c in ind.is_a if isinstance(c, type) and c is not Thing and hasattr(c, "name")
            )
            all_types = sorted(
                {
                    c.name
                    for c in ind.INDIRECT_is_a
                    if isinstance(c, type) and c is not Thing and hasattr(c, "name")
                }
            )
            data_props: dict[str, Any] = {}
            obj_props: dict[str, list[str]] = {}
            for prop in ind.get_properties():
                vals = prop[ind]
                if issubclass(prop, ObjectProperty):
                    val_list = vals if isinstance(vals, list) else [vals]
                    obj_props[prop.name] = sorted(_local_name(v) for v in val_list)
                elif issubclass(prop, DataProperty):
                    data_props[prop.name] = vals

            items.append(
                {
                    "name": ind.name,
                    "iri": ind.iri,
                    "asserted_classes": asserted,
                    "all_classes": all_types,
                    "data_properties": data_props,
                    "object_properties": obj_props,
                }
            )
        return items

    # -------------------------------------------------------------------------
    # Dynamic Layer 2A Domain Authoring (Classes, Properties, Restrictions, SWRL)
    # -------------------------------------------------------------------------
    def define_subclass(
        self,
        class_name: str,
        parent_class_name: str,
        *,
        extra_parents: list[str] | None = None,
        label: str = "",
        comment: str = "",
        target_onto: Any | None = None,
    ) -> Any:
        """Create a Layer 2A industry subclass inheriting from one or more Layer 1/2A classes."""
        if not SAFE_NAME_RE.fullmatch(class_name):
            raise ValueError(f"Invalid OWL class name: {class_name!r}")
        parent_classes = [self.get_class(parent_class_name)]
        for extra in extra_parents or []:
            p_cls = self.get_class(extra)
            if p_cls not in parent_classes:
                parent_classes.append(p_cls)

        onto = target_onto or self.active_schema_onto
        with onto:
            new_cls = types.new_class(class_name, tuple(parent_classes))
            if label:
                new_cls.label = [label]
            if comment:
                new_cls.comment = [comment]
        return new_cls

    def define_defined_class(
        self,
        class_name: str,
        parent_class_name: str,
        equivalent_expression: Any,
        *,
        label: str = "",
        comment: str = "",
        target_onto: Any | None = None,
    ) -> Any:
        """Create a defined (owl:equivalentClass) class for automatic HermiT/Pellet classification."""
        new_cls = self.define_subclass(
            class_name,
            parent_class_name,
            label=label,
            comment=comment,
            target_onto=target_onto,
        )
        onto = target_onto or self.active_schema_onto
        with onto:
            new_cls.equivalent_to = [equivalent_expression]
        return new_cls

    def add_class_restriction(
        self,
        class_name: str,
        property_name: str,
        *,
        kind: str = "some",
        target: str,
        cardinality: int | None = None,
        target_onto: Any | None = None,
    ) -> Any:
        """Attach an OWL restriction (`some`, `only`, `min`, `max`, `exactly`) onto a Layer 2A class."""
        cls = self.get_class(class_name)
        prop = self.get_property(property_name)
        onto = target_onto or self.active_schema_onto

        if issubclass(prop, DataProperty):
            target_obj: Any = _python_type_from_xsd(target)
        else:
            target_obj = self.get_class(target)

        k = kind.strip().lower()
        with onto:
            if k == "some":
                expr = prop.some(target_obj)
            elif k == "only":
                expr = prop.only(target_obj)
            elif k in ("min", "max", "exactly"):
                if cardinality is None or cardinality < 0:
                    raise ValueError(f"Restriction kind '{k}' requires a non-negative integer cardinality.")
                expr = getattr(prop, k)(cardinality, target_obj)
            else:
                raise ValueError(f"Unsupported restriction kind '{kind}'. Expected some, only, min, max, or exactly.")
            cls.is_a.append(expr)
        return expr

    def define_data_property(
        self,
        prop_name: str,
        domain_class_name: str,
        datatype: str = "xsd:string",
        *,
        functional: bool = False,
        label: str = "",
        comment: str = "",
        target_onto: Any | None = None,
    ) -> Any:
        """Create a domain-specific DatatypeProperty in Layer 2A."""
        if not SAFE_NAME_RE.fullmatch(prop_name):
            raise ValueError(f"Invalid OWL property name: {prop_name!r}")
        domain_cls = self.get_class(domain_class_name)
        py_type = _python_type_from_xsd(datatype)
        onto = target_onto or self.active_schema_onto
        bases = (DataProperty, FunctionalProperty) if functional else (DataProperty,)
        with onto:
            prop = types.new_class(prop_name, bases)
            prop.domain = [domain_cls]
            prop.range = [py_type]
            if label:
                prop.label = [label]
            if comment:
                prop.comment = [comment]
        return prop

    def define_object_property(
        self,
        prop_name: str,
        domain_class_name: str,
        range_class_name: str,
        *,
        super_property_name: str | None = None,
        inverse_of: str | None = None,
        transitive: bool = False,
        symmetric: bool = False,
        functional: bool = False,
        label: str = "",
        comment: str = "",
        target_onto: Any | None = None,
    ) -> Any:
        """Create a domain-specific ObjectProperty in Layer 2A."""
        if not SAFE_NAME_RE.fullmatch(prop_name):
            raise ValueError(f"Invalid OWL property name: {prop_name!r}")
        domain_cls = self.get_class(domain_class_name)
        range_cls = self.get_class(range_class_name)
        onto = target_onto or self.active_schema_onto
        base_prop = self.get_property(super_property_name) if super_property_name else ObjectProperty
        bases_list: list[type] = [base_prop]
        if transitive:
            bases_list.append(TransitiveProperty)
        if symmetric:
            bases_list.append(SymmetricProperty)
        if functional:
            bases_list.append(FunctionalProperty)
        with onto:
            prop = types.new_class(prop_name, tuple(bases_list))
            prop.domain = [domain_cls]
            prop.range = [range_cls]
            if inverse_of:
                prop.inverse_property = self.get_property(inverse_of)
            if label:
                prop.label = [label]
            if comment:
                prop.comment = [comment]
        return prop

    def add_disjoint_classes(self, class_names: list[str], *, target_onto: Any | None = None) -> None:
        """Assert pairwise disjointness among a list of domain classes."""
        classes = [self.get_class(name) for name in class_names]
        onto = target_onto or self.active_schema_onto
        with onto:
            AllDisjoint(classes)

    def add_swrl_rule(
        self,
        rule_expression: str,
        *,
        label: str = "",
        comment: str = "",
        target_onto: Any | None = None,
    ) -> Any:
        """Add an executable SWRL rule (evaluated by Pellet) into Layer 2A."""
        onto = target_onto or self.active_schema_onto
        with onto:
            rule = Imp()
            rule.set_as_rule(rule_expression, namespaces=self.loaded_ontologies)
            if label:
                rule.label = [label]
            if comment:
                rule.comment = [comment]
        return rule

    # -------------------------------------------------------------------------
    # Layer 2B Instantiation (Single & Order-Independent Two-Pass Batch)
    # -------------------------------------------------------------------------
    def instantiate_individual(
        self,
        class_name: str,
        individual_name: str,
        *,
        data_properties: dict[str, Any] | None = None,
        object_properties: dict[str, Any] | None = None,
        extra_classes: list[str] | None = None,
        target_onto: Any | None = None,
    ) -> Any:
        """Create or update a single NamedIndividual in Layer 2B and assign typed properties."""
        if not SAFE_NAME_RE.fullmatch(individual_name):
            raise ValueError(f"Invalid individual name: {individual_name!r}")
        cls = self.get_class(class_name)
        onto = target_onto or self.active_instance_onto

        with onto:
            existing = self.get_individual(individual_name)
            if existing is None:
                ind = cls(individual_name, namespace=onto)
            else:
                ind = existing
                if cls not in ind.is_a:
                    ind.is_a.append(cls)

            for extra in extra_classes or []:
                extra_cls = self.get_class(extra)
                if extra_cls not in ind.is_a:
                    ind.is_a.append(extra_cls)

            for prop_name, raw_val in (data_properties or {}).items():
                if raw_val is None or raw_val == "":
                    continue
                prop = self.get_property(prop_name)
                is_func = issubclass(prop, FunctionalProperty)
                if isinstance(raw_val, (list, tuple, set)):
                    coerced_list = [_coerce_literal(v, list(prop.range)) for v in raw_val]
                    if is_func:
                        setattr(ind, prop.python_name, coerced_list[0])
                    else:
                        current = list(getattr(ind, prop.python_name))
                        for item in coerced_list:
                            if item not in current:
                                current.append(item)
                        setattr(ind, prop.python_name, current)
                else:
                    coerced = _coerce_literal(raw_val, list(prop.range))
                    if is_func:
                        setattr(ind, prop.python_name, coerced)
                    else:
                        current = list(getattr(ind, prop.python_name))
                        if coerced not in current:
                            current.append(coerced)
                        setattr(ind, prop.python_name, current)

            for prop_name, raw_target in (object_properties or {}).items():
                if raw_target is None or raw_target == "":
                    continue
                prop = self.get_property(prop_name)
                is_func = issubclass(prop, FunctionalProperty)
                targets_raw = raw_target if isinstance(raw_target, (list, tuple, set)) else [raw_target]
                resolved_targets = []
                for t in targets_raw:
                    if isinstance(t, str):
                        target_ind = self.get_individual(t)
                        if target_ind is None:
                            raise KeyError(
                                f"ObjectProperty '{prop_name}' on '{individual_name}' references "
                                f"unknown individual '{t}'. Instantiate referenced entities first."
                            )
                        resolved_targets.append(target_ind)
                    else:
                        resolved_targets.append(t)

                if is_func:
                    setattr(ind, prop.python_name, resolved_targets[0])
                else:
                    current = list(getattr(ind, prop.python_name))
                    for target_ind in resolved_targets:
                        if target_ind not in current:
                            current.append(target_ind)
                    setattr(ind, prop.python_name, current)

        return ind

    def instantiate_batch(
        self,
        records: list[dict[str, Any]],
        *,
        target_onto: Any | None = None,
        strict: bool = False,
    ) -> BatchInstantiationReport:
        """Order-independent two-pass batch instantiator for Excel/CSV/JSON uploads.

        Each record dict accepts:
            - ``class`` (or ``class_name``): OWL class name (required)
            - ``name`` (or ``individual_name``): OWL individual local name (required)
            - ``extra_classes``: optional list[str]
            - ``data_properties``: optional dict[str, Any]
            - ``object_properties``: optional dict[str, str | list[str]]

        Pass 1 creates all individuals and data properties (so forward references never fail).
        Pass 2 resolves and wires all object property relationships across the batch.
        """
        created = 0
        updated = 0
        links = 0
        names: list[str] = []
        errors: list[dict[str, Any]] = []
        pending_links: list[tuple[int, str, str, dict[str, Any]]] = []

        # Pass 1: Individuals + Data Properties
        for idx, rec in enumerate(records):
            cls_name = rec.get("class") or rec.get("class_name")
            ind_name = rec.get("name") or rec.get("individual_name")
            if not cls_name or not ind_name:
                err = {"row": idx, "stage": "pass1", "error": "Record must include 'class' and 'name'."}
                errors.append(err)
                if strict:
                    raise ValueError(err["error"])
                continue

            existed = self.get_individual(str(ind_name)) is not None
            try:
                self.instantiate_individual(
                    str(cls_name),
                    str(ind_name),
                    data_properties=rec.get("data_properties") or {},
                    extra_classes=rec.get("extra_classes") or [],
                    target_onto=target_onto,
                )
                if existed:
                    updated += 1
                else:
                    created += 1
                names.append(str(ind_name))
                if rec.get("object_properties"):
                    pending_links.append((idx, str(cls_name), str(ind_name), rec["object_properties"]))
            except Exception as exc:
                err = {"row": idx, "individual": str(ind_name), "stage": "pass1", "error": str(exc)}
                errors.append(err)
                if strict:
                    raise

        # Pass 2: Object Property Links
        for idx, cls_name, ind_name, obj_props in pending_links:
            try:
                self.instantiate_individual(
                    cls_name,
                    ind_name,
                    object_properties=obj_props,
                    target_onto=target_onto,
                )
                for val in obj_props.values():
                    if val is None or val == "":
                        continue
                    links += len(val) if isinstance(val, (list, tuple, set)) else 1
            except Exception as exc:
                err = {"row": idx, "individual": ind_name, "stage": "pass2", "error": str(exc)}
                errors.append(err)
                if strict:
                    raise

        return BatchInstantiationReport(
            created_count=created,
            updated_count=updated,
            total_records=len(records),
            object_links_created=links,
            individual_names=names,
            errors=errors,
        )

    # -------------------------------------------------------------------------
    # Integrated Pipeline Operations: Reasoning, RDF Export & SHACL Gate 1
    # -------------------------------------------------------------------------
    def run_reasoner(
        self,
        config: ReasonerConfig | None = None,
        *,
        inferred_owl_path: Path | str | None = None,
    ) -> ReasoningReport:
        """Run HermiT and/or Pellet reasoning over all currently loaded layers in this World."""
        report = run_reasoning(
            self.world,
            self.loaded_ontologies,
            config=config,
            inferred_owl_path=inferred_owl_path,
        )
        self.last_reasoning_report = report
        return report

    def to_rdf_graph(self, extra_namespaces: dict[str, str] | None = None) -> Graph:
        """Project the full owlready2 World (Layer 1 + 2A + 2B + Reasoner Inferences) into an rdflib Graph."""
        return RDFBridge(extra_namespaces=extra_namespaces).graph_from_world(self.world)

    def save_ontology(
        self,
        output_path: Path | str,
        *,
        onto: Any | None = None,
        rdf_format: str = "rdfxml",
    ) -> Path:
        """Persist a specific ontology layer (defaults to active instance/domain ontology)."""
        target = Path(output_path).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        chosen = onto or self.active_instance_onto
        chosen.save(file=str(target), format=rdf_format)
        return target

    def export_artifacts(
        self,
        output_dir: Path | str,
        stem: str,
        *,
        extra_namespaces: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Export self-contained materialized artifacts: `<stem>.owl`, `<stem>.ttl`, and `<stem>.jsonld`."""
        out_dir = Path(output_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        bridge = RDFBridge(extra_namespaces=extra_namespaces)
        graph = bridge.graph_from_world(self.world)

        owl_path = bridge.to_owl(graph, out_dir / f"{stem}.owl")
        ttl_path = out_dir / f"{stem}.ttl"
        jsonld_path = out_dir / f"{stem}.jsonld"
        bridge.to_turtle(graph, output_path=ttl_path)
        bridge.to_jsonld(graph, output_path=jsonld_path)

        return {
            "owl": str(owl_path),
            "ttl": str(ttl_path),
            "jsonld": str(jsonld_path),
        }

    def validate_shacl(
        self,
        *,
        domain_shape_paths: list[Path | str] | None = None,
        include_core_shapes: bool = True,
        inference: str = "rdfs",
    ) -> ValidationReport:
        """Run pySHACL Gate 1 validation on the active (and optionally reasoned) RDF graph."""
        graph = self.to_rdf_graph()
        validator = SHACLValidator(
            shape_paths=domain_shape_paths,
            include_core_shapes=include_core_shapes,
        )
        return validator.validate_graph(graph, inference=inference)
