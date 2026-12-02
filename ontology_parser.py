#!/usr/bin/env python3
"""
OWL Ontology Parser & Verbalizer for the Construction Company Domain.

Parses OWL classes, transitive subclass hierarchies, object/datatype properties,
domains/ranges, inverse properties, existential/universal/value restrictions,
numeric facet restrictions, union/intersection equivalent classes, and
disjointness axioms directly from RDF/XML without heavy external OWL dependencies.
"""

from collections import deque
from dataclasses import dataclass, field
import logging
import os
import re
from typing import Dict, List, Optional, Pattern, Set, Tuple
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)

# Standard RDF/RDFS/OWL XML namespaces used in Protégé-exported OWL files
NS: Dict[str, str] = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}

# Module-level synonym dictionary mapping domain terms/plurals to canonical OWL classes.
# Precompiled with word boundaries at parse time to avoid substring false positives.
SYNONYM_MAP: Dict[str, str] = {
    "company": "ConstructionCompany",
    "firm": "ConstructionCompany",
    "apexbuild": "ConstructionCompany",
    "client": "Customer",
    "clients": "Customer",
    "customers": "Customer",
    "staff": "Employee",
    "employees": "Employee",
    "worker": "ConstructionWorker",
    "workers": "ConstructionWorker",
    "manual worker": "ManualWorker",
    "electricians": "Electrician",
    "plumbers": "Plumber",
    "site manager": "SiteManager",
    "site managers": "SiteManager",
    "architects": "Architect",
    "designers": "Designer",
    "management": "ManagementRole",
    "suppliers": "Supplier",
    "vendor": "Supplier",
    "vendors": "Supplier",
    "procurement": "Supplier",
    "materials": "Material",
    "timber": "Wood",
    "wooden": "WoodenHouse",
    "clt": "Wood",
    "rebar": "Steel",
    "bricks": "Brick",
    "masonry": "Brick",
    "machinery": "ConstructionMachine",
    "machines": "ConstructionMachine",
    "equipment": "ConstructionMachine",
    "fleet": "ConstructionMachine",
    "excavators": "Excavator",
    "digger": "Excavator",
    "cranes": "Crane",
    "loaders": "Loader",
    "trucks": "Truck",
    "mixer": "Truck",
    "eurovea": "EuroveaTower",
    "skyscraper": "EuroveaTower",
    "empire state": "EmpireStateBuilding",
    "famous": "FamousProject",
    "villa": "FamilyHouseExample",
    "záhorie": "FamilyHouseExample",
    "zahorie": "FamilyHouseExample",
    "family house": "FamilyHouse",
    "family houses": "FamilyHouse",
    "apartments": "ApartmentBuilding",
    "residential": "ResidentialProject",
    "commercial": "CommercialProject",
    "office": "OfficeBuilding",
    "industrial": "IndustrialProject",
    "renovation": "Reconstruction",
    "reconstructions": "Reconstruction",
    "retrofit": "Reconstruction",
    "phases": "ConstructionPhase",
    "stages": "ConstructionPhase",
    "workflow": "ConstructionPhase",
    "historical": "HistoricalProject",
    "mid-century": "MidCenturyProject",
    "modern": "ModernProject",
    "future": "FutureProject",
    "2027": "FutureProject",
    "2026": "FamilyHouseExample",
    "2023": "EuroveaTower",
    "1931": "EmpireStateBuilding",
}


def local_name(uri: str) -> str:
    """Extract the local identifier from a full RDF/OWL URI."""
    if not uri:
        return ""
    if "#" in uri:
        return uri.split("#")[-1]
    return uri.rstrip("/").split("/")[-1]


def camel_to_words(name: str) -> str:
    """Convert CamelCase identifier (e.g., 'ResidentialProject') to 'residential project'."""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1 \2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s1).lower()


def _append_unique(target: List[str], value: str) -> None:
    """Append value to list while preserving insertion order and preventing duplicates."""
    if value and value not in target:
        target.append(value)


@dataclass
class OntologyClassInfo:
    """Structured representation of a single OWL Class and its logical axioms."""

    name: str
    uri: str
    superclasses: List[str] = field(default_factory=list)
    subclasses: List[str] = field(default_factory=list)
    restrictions: List[str] = field(default_factory=list)
    equivalents: List[str] = field(default_factory=list)
    disjoints: List[str] = field(default_factory=list)
    related_terms: Set[str] = field(default_factory=set)

    def to_verbalized_text(self, all_superclasses: Optional[List[str]] = None) -> str:
        """Verbalize OWL class axioms into natural-language English statements for RAG indexing."""
        lines = [f"OWL Ontology Class: {self.name} ({camel_to_words(self.name)})"]
        if self.superclasses:
            lines.append(f"- Direct Superclasses (rdfs:subClassOf): {', '.join(sorted(self.superclasses))}")
        if all_superclasses and set(all_superclasses) != set(self.superclasses):
            lines.append(f"- Inherited Superclasses (Transitive): {', '.join(sorted(set(all_superclasses)))}")
        if self.subclasses:
            lines.append(f"- Direct Subclasses: {', '.join(sorted(self.subclasses))}")
        if self.equivalents:
            for eq in sorted(self.equivalents):
                lines.append(f"- Equivalent Class Definition (owl:equivalentClass): {eq}")
        if self.restrictions:
            for restr in sorted(self.restrictions):
                lines.append(f"- Formal OWL Restriction: {restr}")
        if self.disjoints:
            lines.append(f"- Disjoint With (owl:disjointWith): {', '.join(sorted(self.disjoints))}")
        return "\n".join(lines)


@dataclass
class OntologyPropertyInfo:
    """Structured representation of an OWL ObjectProperty or DatatypeProperty."""

    name: str
    prop_type: str  # "ObjectProperty" or "DatatypeProperty"
    domains: List[str] = field(default_factory=list)
    ranges: List[str] = field(default_factory=list)
    sub_properties_of: List[str] = field(default_factory=list)
    inverse_of: List[str] = field(default_factory=list)

    def to_verbalized_text(self) -> str:
        """Verbalize OWL property domain, range, and inverse axioms into English text."""
        lines = [f"OWL {self.prop_type}: {self.name} ({camel_to_words(self.name)})"]
        if self.domains:
            lines.append(f"- Domain (rdfs:domain): {', '.join(sorted(self.domains))}")
        if self.ranges:
            lines.append(f"- Range (rdfs:range): {', '.join(sorted(self.ranges))}")
        if self.sub_properties_of:
            lines.append(f"- SubProperty Of (rdfs:subPropertyOf): {', '.join(sorted(self.sub_properties_of))}")
        if self.inverse_of:
            lines.append(f"- Inverse Property Of (owl:inverseOf): {', '.join(sorted(self.inverse_of))}")
        return "\n".join(lines)


class ConstructionOntology:
    """Parser, graph traverser, and entity matcher for an OWL RDF/XML ontology."""

    def __init__(self, owl_path: str) -> None:
        self.owl_path: str = owl_path
        self.owl_filename: str = os.path.basename(owl_path)
        self.classes: Dict[str, OntologyClassInfo] = {}
        self.properties: Dict[str, OntologyPropertyInfo] = {}
        self._entity_patterns: List[Tuple[Pattern[str], str]] = []
        self._parse()

    def _parse_datatype_restriction(self, dt_elem: ET.Element) -> str:
        """Parse XSD numeric facet bounds (e.g., year >= 2000 and < 2026)."""
        on_dt = dt_elem.find("owl:onDatatype", NS)
        dt_name = (
            local_name(on_dt.attrib.get(f"{{{NS['rdf']}}}resource", "integer"))
            if on_dt is not None
            else "integer"
        )
        with_restr = dt_elem.find("owl:withRestrictions", NS)
        bounds: List[str] = []
        if with_restr is not None:
            for desc in with_restr.findall("rdf:Description", NS):
                for child in desc:
                    tag_local = local_name(child.tag)
                    val = (child.text or "").strip()
                    if tag_local == "minInclusive":
                        bounds.append(f">= {val}")
                    elif tag_local == "maxExclusive":
                        bounds.append(f"< {val}")
                    elif tag_local == "maxInclusive":
                        bounds.append(f"<= {val}")
                    elif tag_local == "minExclusive":
                        bounds.append(f"> {val}")
        if bounds:
            return f"{dt_name}[{' and '.join(bounds)}]"
        return dt_name

    def _parse_restriction(self, restr_elem: ET.Element) -> Tuple[str, Set[str]]:
        """Return a human-readable restriction string and referenced entity identifiers."""
        referenced: Set[str] = set()
        on_prop_elem = restr_elem.find("owl:onProperty", NS)
        prop_name = (
            local_name(on_prop_elem.attrib.get(f"{{{NS['rdf']}}}resource", ""))
            if on_prop_elem is not None
            else "unknownProperty"
        )
        if prop_name:
            referenced.add(prop_name)

        some_elem = restr_elem.find("owl:someValuesFrom", NS)
        all_elem = restr_elem.find("owl:allValuesFrom", NS)
        val_elem = restr_elem.find("owl:hasValue", NS)

        if some_elem is not None:
            res_attr = some_elem.attrib.get(f"{{{NS['rdf']}}}resource")
            if res_attr:
                target = local_name(res_attr)
                referenced.add(target)
                return (
                    f"{prop_name} some {target} (existential: must have at least one {target})",
                    referenced,
                )
            dt_elem = some_elem.find("rdfs:Datatype", NS)
            if dt_elem is not None:
                dt_str = self._parse_datatype_restriction(dt_elem)
                return f"{prop_name} some {dt_str}", referenced

        if all_elem is not None:
            res_attr = all_elem.attrib.get(f"{{{NS['rdf']}}}resource")
            if res_attr:
                target = local_name(res_attr)
                referenced.add(target)
                return (
                    f"{prop_name} only {target} (universal owl:allValuesFrom: all values must be {target})",
                    referenced,
                )

        if val_elem is not None:
            val_text = (val_elem.text or "").strip()
            return (
                f"{prop_name} value {val_text} (exact value owl:hasValue = {val_text})",
                referenced,
            )

        return f"{prop_name} restriction", referenced

    def _compile_entity_patterns(self) -> None:
        """
        Precompile word-boundary regexes for all OWL classes, properties, and synonyms.

        Using \\b word boundaries prevents false-positive matches on substrings
        (e.g., 'firm' matching 'confirm', 'name' matching 'filename', 'year' matching 'yearly').
        """
        patterns: List[Tuple[Pattern[str], str]] = []
        seen_pairs: Set[Tuple[str, str]] = set()

        def register(term: str, target_entity: str) -> None:
            clean_term = term.strip().lower()
            if not clean_term:
                return
            key = (clean_term, target_entity)
            if key in seen_pairs:
                return
            seen_pairs.add(key)
            regex = re.compile(rf"\b{re.escape(clean_term)}\b", re.IGNORECASE)
            patterns.append((regex, target_entity))

        for cname in self.classes:
            register(cname, cname)
            register(camel_to_words(cname), cname)

        for pname in self.properties:
            register(pname, pname)
            register(camel_to_words(pname), pname)

        for kw, target in SYNONYM_MAP.items():
            if target in self.classes or target in self.properties:
                register(kw, target)

        self._entity_patterns = patterns

    def _parse(self) -> None:
        """Parse properties, classes, and logical axioms from the OWL RDF/XML file."""
        if not os.path.exists(self.owl_path):
            logger.error("OWL ontology file not found: %s", self.owl_path)
            raise FileNotFoundError(f"OWL ontology file not found: {self.owl_path}")

        try:
            tree = ET.parse(self.owl_path)
            root = tree.getroot()
        except ET.ParseError as exc:
            logger.exception("Failed to parse OWL XML file: %s", self.owl_path)
            raise ValueError(f"Invalid OWL XML syntax in {self.owl_path}: {exc}") from exc

        # 1. Parse ObjectProperties and DatatypeProperties
        for prop_tag, prop_type in [
            ("owl:ObjectProperty", "ObjectProperty"),
            ("owl:DatatypeProperty", "DatatypeProperty"),
        ]:
            for elem in root.findall(prop_tag, NS):
                uri = elem.attrib.get(f"{{{NS['rdf']}}}about", "")
                pname = local_name(uri)
                if not pname:
                    continue
                info = self.properties.setdefault(
                    pname, OntologyPropertyInfo(name=pname, prop_type=prop_type)
                )
                for dom in elem.findall("rdfs:domain", NS):
                    _append_unique(info.domains, local_name(dom.attrib.get(f"{{{NS['rdf']}}}resource", "")))
                for rng in elem.findall("rdfs:range", NS):
                    _append_unique(info.ranges, local_name(rng.attrib.get(f"{{{NS['rdf']}}}resource", "")))
                for subp in elem.findall("rdfs:subPropertyOf", NS):
                    _append_unique(
                        info.sub_properties_of,
                        local_name(subp.attrib.get(f"{{{NS['rdf']}}}resource", "")),
                    )
                for inv in elem.findall("owl:inverseOf", NS):
                    _append_unique(info.inverse_of, local_name(inv.attrib.get(f"{{{NS['rdf']}}}resource", "")))

        # Ensure symmetric inverseOf visibility across property pairs
        for pname, pinfo in list(self.properties.items()):
            for inv in pinfo.inverse_of:
                if inv in self.properties:
                    _append_unique(self.properties[inv].inverse_of, pname)

        # 2. Parse Classes (a class URI can appear across multiple <owl:Class> blocks)
        for elem in root.findall("owl:Class", NS):
            uri = elem.attrib.get(f"{{{NS['rdf']}}}about", "")
            cname = local_name(uri)
            if not cname:
                continue
            cinfo = self.classes.setdefault(cname, OntologyClassInfo(name=cname, uri=uri))

            # rdfs:subClassOf (either a direct superclass resource or a nested owl:Restriction)
            for sub_elem in elem.findall("rdfs:subClassOf", NS):
                res_attr = sub_elem.attrib.get(f"{{{NS['rdf']}}}resource")
                if res_attr:
                    parent_name = local_name(res_attr)
                    if parent_name:
                        _append_unique(cinfo.superclasses, parent_name)
                        cinfo.related_terms.add(parent_name)
                        parent_info = self.classes.setdefault(
                            parent_name, OntologyClassInfo(name=parent_name, uri=res_attr)
                        )
                        _append_unique(parent_info.subclasses, cname)
                        parent_info.related_terms.add(cname)
                else:
                    restr = sub_elem.find("owl:Restriction", NS)
                    if restr is not None:
                        r_text, refs = self._parse_restriction(restr)
                        _append_unique(cinfo.restrictions, r_text)
                        cinfo.related_terms.update(refs)

            # owl:disjointWith (symmetric relation)
            for disj_elem in elem.findall("owl:disjointWith", NS):
                d_uri = disj_elem.attrib.get(f"{{{NS['rdf']}}}resource", "")
                d_name = local_name(d_uri)
                if d_name:
                    _append_unique(cinfo.disjoints, d_name)
                    cinfo.related_terms.add(d_name)
                    d_info = self.classes.setdefault(
                        d_name, OntologyClassInfo(name=d_name, uri=d_uri)
                    )
                    _append_unique(d_info.disjoints, cname)
                    d_info.related_terms.add(cname)

            # owl:equivalentClass (unionOf roles, intersectionOf ProjectPeriod rules)
            for eq_elem in elem.findall("owl:equivalentClass", NS):
                inner_cls = eq_elem.find("owl:Class", NS)
                if inner_cls is None:
                    continue

                union_elem = inner_cls.find("owl:unionOf", NS)
                if union_elem is not None:
                    members: List[str] = []
                    for desc in union_elem.findall("rdf:Description", NS):
                        m_name = local_name(desc.attrib.get(f"{{{NS['rdf']}}}about", ""))
                        if m_name:
                            _append_unique(members, m_name)
                            cinfo.related_terms.add(m_name)
                            m_info = self.classes.setdefault(
                                m_name, OntologyClassInfo(name=m_name, uri="")
                            )
                            m_info.related_terms.add(cname)
                    if members:
                        _append_unique(cinfo.equivalents, f"Union of ({' OR '.join(members)})")

                inter_elem = inner_cls.find("owl:intersectionOf", NS)
                if inter_elem is not None:
                    parts: List[str] = []
                    for restr in inter_elem.findall("owl:Restriction", NS):
                        r_text, refs = self._parse_restriction(restr)
                        _append_unique(parts, r_text)
                        cinfo.related_terms.update(refs)
                    if parts:
                        _append_unique(cinfo.equivalents, f"Intersection of ({' AND '.join(parts)})")

        self._compile_entity_patterns()
        logger.info(
            "Parsed OWL ontology '%s': %d classes, %d properties, %d entity regex patterns.",
            self.owl_filename,
            len(self.classes),
            len(self.properties),
            len(self._entity_patterns),
        )

    def get_transitive_superclasses(self, class_name: str) -> List[str]:
        """Traverse rdfs:subClassOf upwards using O(1) BFS queue to collect all ancestors."""
        visited: List[str] = []
        seen: Set[str] = set()
        queue = deque(
            self.classes.get(class_name, OntologyClassInfo(name=class_name, uri="")).superclasses
        )
        while queue:
            curr = queue.popleft()
            if curr not in seen:
                seen.add(curr)
                visited.append(curr)
                if curr in self.classes:
                    for sup in self.classes[curr].superclasses:
                        if sup not in seen:
                            queue.append(sup)
        return visited

    def get_transitive_subclasses(self, class_name: str) -> List[str]:
        """Traverse rdfs:subClassOf downwards using O(1) BFS queue to collect all descendants."""
        visited: List[str] = []
        seen: Set[str] = set()
        queue = deque(
            self.classes.get(class_name, OntologyClassInfo(name=class_name, uri="")).subclasses
        )
        while queue:
            curr = queue.popleft()
            if curr not in seen:
                seen.add(curr)
                visited.append(curr)
                if curr in self.classes:
                    for sub in self.classes[curr].subclasses:
                        if sub not in seen:
                            queue.append(sub)
        return visited

    def get_all_verbalized_chunks(self) -> List[Dict]:
        """Return self-contained verbalized OWL class and property chunks for RAG indexing."""
        chunks: List[Dict] = []
        for cname, cinfo in sorted(self.classes.items()):
            all_sups = self.get_transitive_superclasses(cname)
            all_subs = self.get_transitive_subclasses(cname)
            text = cinfo.to_verbalized_text(all_superclasses=all_sups)
            if all_subs and set(all_subs) != set(cinfo.subclasses):
                text += f"\n- All Transitive Subclasses: {', '.join(sorted(set(all_subs)))}"

            # Materialize inherited restrictions so each class chunk is self-contained for retrieval
            inherited_restr: List[str] = []
            for sup in all_sups:
                if sup in self.classes:
                    for restr in self.classes[sup].restrictions:
                        entry = f"(Inherited from {sup}) {restr}"
                        if entry not in inherited_restr:
                            inherited_restr.append(entry)
            if inherited_restr:
                text += "\n- Inherited Restrictions:\n  " + "\n  ".join(inherited_restr)

            chunks.append(
                {
                    "id": f"OWL_CLASS_{cname}",
                    "source": self.owl_filename,
                    "source_type": "ontology_class",
                    "entity_name": cname,
                    "page": 1,
                    "text": text,
                    "ontology_classes": sorted(
                        {cname} | set(all_sups) | set(cinfo.subclasses) | set(cinfo.related_terms)
                    ),
                }
            )

        for pname, pinfo in sorted(self.properties.items()):
            chunks.append(
                {
                    "id": f"OWL_PROP_{pname}",
                    "source": self.owl_filename,
                    "source_type": "ontology_property",
                    "entity_name": pname,
                    "page": 1,
                    "text": pinfo.to_verbalized_text(),
                    "ontology_classes": sorted(set(pinfo.domains) | set(pinfo.ranges) | {pname}),
                }
            )
        return chunks

    def match_entities_in_text(self, text: str) -> List[str]:
        """Detect canonical OWL classes and properties in English text using word boundaries."""
        if not text:
            return []
        matched: Set[str] = set()
        for regex, target_entity in self._entity_patterns:
            if regex.search(text):
                matched.add(target_entity)
        return sorted(matched)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    owl_file = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "stavebna_firma_ontology - kópia.owl",
    )
    onto = ConstructionOntology(owl_file)
    print(f"Loaded {len(onto.classes)} OWL classes and {len(onto.properties)} OWL properties.")
    chunks = onto.get_all_verbalized_chunks()
    print(f"Generated {len(chunks)} verbalized ontology chunks.")

    # Verify word-boundary matcher eliminates substring false positives
    false_pos_sample = "We confirm that the yearly filename check passed."
    assert onto.match_entities_in_text(false_pos_sample) == [], (
        f"Unexpected false positives: {onto.match_entities_in_text(false_pos_sample)}"
    )
    print("Word-boundary false-positive check: PASSED")

    print("\nSample verbalized chunk (EuroveaTower):")
    print(
        onto.classes["EuroveaTower"].to_verbalized_text(
            onto.get_transitive_superclasses("EuroveaTower")
        )
    )
