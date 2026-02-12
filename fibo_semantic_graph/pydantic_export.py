"""Pydantic model exporter for the FIBO Semantic Graph.

Merges three data layers -- SKOS property edges, OWL class restrictions,
and R2RML column mappings -- into portable Pydantic ``BaseModel`` source
code.  Each field is typed as either a **relationship** to another model
or a **direct value** resolved from a data source.

Usage::

    from fibo_semantic_graph.pydantic_export import export_pydantic_models

    code = export_pydantic_models(graph, class_uris, owl_enricher=enricher)
    Path("fibo_models.py").write_text(code)
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.owl_enricher import OWLEnricher, _normalize_fibo_path

logger = logging.getLogger(__name__)


# ── XSD → Python type map ────────────────────────────────────────────

XSD_TO_PYTHON: dict[str, str] = {
    "boolean": "bool",
    "bool": "bool",
    "string": "str",
    "str": "str",
    "integer": "int",
    "int": "int",
    "long": "int",
    "float": "float",
    "double": "float",
    "decimal": "float",
    "date": "str",
    "dateTime": "str",
    "nonNegativeInteger": "int",
    "positiveInteger": "int",
    "anyURI": "str",
}


# ── FieldSpec dataclass ──────────────────────────────────────────────


@dataclass
class FieldSpec:
    """Merged specification for a single Pydantic model field.

    Combines information from SKOS properties, OWL restrictions,
    and R2RML column mappings into a unified representation.
    """

    field_name: str
    """Python-safe snake_case identifier."""

    python_type: str
    """Type annotation string: ``str``, ``int``, ``CardAccount``, etc."""

    is_relationship: bool
    """True when the target is another ClassConcept model."""

    is_optional: bool = True
    """True unless OWL cardinality requires at least one value."""

    is_list: bool = False
    """True when max cardinality > 1."""

    description: str = ""
    """Human-readable description for ``Field(description=...)``."""

    source_property_uri: str = ""
    """SKOS or OWL property URI that sourced this field."""

    target_class_name: str | None = None
    """PascalCase model name for relationship targets."""

    column_name: str | None = None
    """R2RML data source column name (if resolved)."""

    column_datatype: str | None = None
    """XSD datatype from R2RML (e.g. ``xsd:date``)."""

    restriction_kind: str | None = None
    """OWL restriction type: ``some``, ``min``, ``max``, ``exact``."""

    cardinality: int | None = None
    """Numeric cardinality from OWL restriction."""

    inherited_from: str | None = None
    """Parent class name if this field comes from inheritance."""


# ── Private helpers ──────────────────────────────────────────────────


def _label_to_snake(label: str) -> str:
    """Convert a label to a Python-safe snake_case identifier.

    Examples::

        'has date of birth'  -> 'has_date_of_birth'
        'hasDateOfBirth'     -> 'has_date_of_birth'
        'is played by'       -> 'is_played_by'
    """
    # Insert underscores before uppercase runs in camelCase
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", label)
    # Replace non-alphanumeric with underscore
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s)
    s = s.strip("_").lower()
    # Collapse multiple underscores
    s = re.sub(r"_+", "_", s)
    # Prefix with _ if starts with digit
    if s and s[0].isdigit():
        s = "_" + s
    return s or "unknown_field"


def _label_to_pascal(label: str) -> str:
    """Convert a label to PascalCase class name.

    Examples::

        'person'         -> 'Person'
        'date of birth'  -> 'DateOfBirth'
        'e-commerce'     -> 'ECommerce'
    """
    words = re.split(r"[\s\-_]+", label.strip())
    pascal = "".join(w.capitalize() for w in words if w)
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", pascal)
    if cleaned and cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return cleaned or "Unknown"


def _xsd_short(datatype: str) -> str:
    """Strip ``xsd:`` prefix from a datatype string.

    ``'xsd:string'`` → ``'string'``, ``'xsd:date'`` → ``'date'``.
    """
    if ":" in datatype:
        return datatype.rsplit(":", 1)[-1]
    return datatype


def _python_type_from_xsd(xsd_short: str) -> str:
    """Map an XSD short name to a Python type string."""
    return XSD_TO_PYTHON.get(xsd_short, "str")


def _uri_fragment(uri: str) -> str:
    """Extract local name from a URI."""
    if "/" in uri:
        return uri.rsplit("/", 1)[-1]
    if ":" in uri:
        return uri.rsplit(":", 1)[-1]
    return uri


# ── PydanticExporter ─────────────────────────────────────────────────


class PydanticExporter:
    """Exports FIBO ClassConcepts as portable Pydantic BaseModel source code.

    Merges three data layers:

    1. SKOS graph properties (``FIBOSemanticGraph``)
    2. OWL class restrictions (``OWLEnricher``, optional)
    3. R2RML column mappings (registered ``R2RMLMapping`` objects)

    Parameters
    ----------
    graph:
        The populated semantic graph.
    owl_enricher:
        Optional OWL enricher for restriction data.
    include_inherited:
        If True (default), include OWL restrictions inherited from parents.
    """

    def __init__(
        self,
        graph: FIBOSemanticGraph,
        owl_enricher: OWLEnricher | None = None,
        *,
        include_inherited: bool = True,
    ) -> None:
        self._graph = graph
        self._owl = owl_enricher
        self._include_inherited = include_inherited

        # Build URI → PascalCase class name cache
        self._name_cache: dict[str, str] = {}
        seen_names: dict[str, str] = {}  # name → first uri
        for uri, node in sorted(graph.class_concepts.items()):
            label = node.pref_label.strip() if node.pref_label else ""
            base = _label_to_pascal(label) if label else _label_to_pascal(_uri_fragment(uri))
            name = base
            n = 2
            while name in seen_names and seen_names[name] != uri:
                name = f"{base}_{n}"
                n += 1
            seen_names[name] = uri
            self._name_cache[uri] = name

    def _class_name(self, uri: str) -> str:
        """Get the PascalCase class name for a concept URI."""
        if uri in self._name_cache:
            return self._name_cache[uri]
        return _label_to_pascal(_uri_fragment(uri))

    # ── Field collection from each layer ─────────────────────────

    def _collect_skos_fields(self, class_uri: str) -> dict[str, FieldSpec]:
        """Collect fields from SKOS outgoing property edges."""
        fields: dict[str, FieldSpec] = {}
        for prop in self._graph.get_properties_of(class_uri):
            prop_key = _normalize_fibo_path(prop["property_uri"])
            field_name = _label_to_snake(prop["pref_label"])
            target_name = self._class_name(prop["target_uri"])

            fields[prop_key] = FieldSpec(
                field_name=field_name,
                python_type=target_name,
                is_relationship=True,
                is_optional=True,
                description=prop.get("definition", "") or "",
                source_property_uri=prop["property_uri"],
                target_class_name=target_name,
            )
        return fields

    def _collect_owl_fields(self, class_uri: str) -> dict[str, FieldSpec]:
        """Collect fields from OWL restrictions."""
        if self._owl is None:
            return {}

        if self._include_inherited:
            restrictions = self._owl.get_restrictions(class_uri)
        else:
            restrictions = self._owl.get_direct_restrictions(class_uri)

        fields: dict[str, FieldSpec] = {}
        for r in restrictions:
            prop_key = _normalize_fibo_path(r.property_uri)
            field_name = _label_to_snake(r.property_label)

            # Determine type
            if r.target_uri and r.target_label:
                # Object property → relationship
                target_name = _label_to_pascal(r.target_label)
                python_type = target_name
                is_relationship = True
            elif r.datatype:
                # Datatype property → direct value
                python_type = _python_type_from_xsd(r.datatype)
                target_name = None
                is_relationship = False
            else:
                python_type = "str"
                target_name = None
                is_relationship = False

            # Determine optionality
            is_optional = not r.is_required
            is_list = False
            if r.cardinality is not None and r.restriction_kind == "max" and r.cardinality > 1:
                is_list = True
            if r.cardinality is not None and r.restriction_kind == "exact" and r.cardinality > 1:
                is_list = True

            # Build description
            desc_parts = []
            if r.restriction_kind:
                if r.target_label:
                    desc_parts.append(f"{r.restriction_kind} {r.target_label}")
                elif r.datatype:
                    desc_parts.append(f"{r.restriction_kind} {r.datatype}")
            if r.cardinality is not None:
                desc_parts.append(f"cardinality={r.cardinality}")
            if r.inherited:
                desc_parts.append(f"inherited from {r.source_class_label}")

            inherited_from = r.source_class_label if r.inherited else None

            fields[prop_key] = FieldSpec(
                field_name=field_name,
                python_type=python_type,
                is_relationship=is_relationship,
                is_optional=is_optional,
                is_list=is_list,
                description=" | ".join(desc_parts),
                source_property_uri=r.property_uri,
                target_class_name=target_name,
                restriction_kind=r.restriction_kind,
                cardinality=r.cardinality,
                inherited_from=inherited_from,
            )
        return fields

    def _collect_r2rml_fields(self, class_uri: str) -> dict[str, FieldSpec]:
        """Collect fields from R2RML column mappings."""
        fields: dict[str, FieldSpec] = {}
        for mapping in self._graph.get_mappings_for(class_uri):
            for cm in mapping.column_mappings:
                prop_key = _normalize_fibo_path(cm.property_concept_uri)
                field_name = _label_to_snake(cm.column_name)

                if cm.is_foreign_key:
                    # Foreign key → relationship
                    python_type = "str"
                    target_name = None
                    is_relationship = True
                    desc = f"FK column: {cm.column_name}"
                    if cm.parent_triples_map_uri:
                        desc += f" -> {cm.parent_triples_map_uri}"
                elif cm.datatype:
                    xsd = _xsd_short(cm.datatype)
                    python_type = _python_type_from_xsd(xsd)
                    target_name = None
                    is_relationship = False
                    desc = f"column: {cm.column_name} ({cm.datatype})"
                else:
                    python_type = "str"
                    target_name = None
                    is_relationship = False
                    desc = f"column: {cm.column_name}"

                fields[prop_key] = FieldSpec(
                    field_name=field_name,
                    python_type=python_type,
                    is_relationship=is_relationship,
                    is_optional=True,
                    description=desc,
                    source_property_uri=cm.property_concept_uri,
                    target_class_name=target_name,
                    column_name=cm.column_name,
                    column_datatype=cm.datatype,
                )
        return fields

    # ── Merge ────────────────────────────────────────────────────

    def _merge_fields(
        self,
        skos: dict[str, FieldSpec],
        owl: dict[str, FieldSpec],
        r2rml: dict[str, FieldSpec],
    ) -> list[FieldSpec]:
        """Merge fields from all three layers by normalized property key.

        Priority: OWL enriches SKOS, R2RML enriches both.
        """
        all_keys = list(dict.fromkeys(list(skos) + list(owl) + list(r2rml)))
        merged: list[FieldSpec] = []
        seen_names: set[str] = set()

        for key in all_keys:
            s = skos.get(key)
            o = owl.get(key)
            r = r2rml.get(key)

            # Start with best base
            if o is not None:
                spec = FieldSpec(
                    field_name=o.field_name,
                    python_type=o.python_type,
                    is_relationship=o.is_relationship,
                    is_optional=o.is_optional,
                    is_list=o.is_list,
                    description=o.description,
                    source_property_uri=o.source_property_uri,
                    target_class_name=o.target_class_name,
                    restriction_kind=o.restriction_kind,
                    cardinality=o.cardinality,
                    inherited_from=o.inherited_from,
                )
            elif s is not None:
                spec = FieldSpec(
                    field_name=s.field_name,
                    python_type=s.python_type,
                    is_relationship=s.is_relationship,
                    is_optional=s.is_optional,
                    description=s.description,
                    source_property_uri=s.source_property_uri,
                    target_class_name=s.target_class_name,
                )
            else:
                spec = FieldSpec(
                    field_name=r.field_name,
                    python_type=r.python_type,
                    is_relationship=r.is_relationship,
                    is_optional=r.is_optional,
                    description=r.description,
                    source_property_uri=r.source_property_uri,
                    target_class_name=r.target_class_name,
                )

            # Enrich with SKOS description if OWL base lacks it
            if s is not None and not spec.description:
                spec.description = s.description

            # Enrich with R2RML column info
            if r is not None:
                spec.column_name = r.column_name
                spec.column_datatype = r.column_datatype
                # If R2RML says FK, confirm relationship
                if r.is_relationship and not spec.is_relationship:
                    spec.is_relationship = True
                # Append column source to description
                col_note = f"column: {r.column_name}"
                if spec.description and col_note not in spec.description:
                    spec.description = f"{spec.description} | {col_note}"
                elif not spec.description:
                    spec.description = col_note

            # Deduplicate field names
            name = spec.field_name
            if name in seen_names:
                n = 2
                while f"{name}_{n}" in seen_names:
                    n += 1
                spec.field_name = f"{name}_{n}"
            seen_names.add(spec.field_name)

            merged.append(spec)

        return sorted(merged, key=lambda f: (f.inherited_from is not None, f.field_name))

    # ── Public API ───────────────────────────────────────────────

    def build_field_specs(self, class_uri: str) -> list[FieldSpec]:
        """Build the merged field list for a single concept.

        Combines SKOS properties, OWL restrictions, and R2RML columns.
        """
        skos = self._collect_skos_fields(class_uri)
        owl = self._collect_owl_fields(class_uri)
        r2rml = self._collect_r2rml_fields(class_uri)
        return self._merge_fields(skos, owl, r2rml)

    def get_export_order(self, class_uris: list[str]) -> list[str]:
        """Return class URIs in topological order (parents first)."""
        uri_set = set(class_uris)
        visited: set[str] = set()
        order: list[str] = []

        def visit(uri: str) -> None:
            if uri in visited or uri not in uri_set:
                return
            visited.add(uri)
            node = self._graph.class_concepts.get(uri)
            if node:
                for parent_uri in node.broader_uris:
                    if parent_uri in uri_set:
                        visit(parent_uri)
            order.append(uri)

        for uri in class_uris:
            visit(uri)
        return order

    def _resolve_ancestors(self, class_uris: list[str]) -> list[str]:
        """Expand the URI set to include all ancestors in the graph."""
        result = set(class_uris)
        queue = list(class_uris)
        while queue:
            uri = queue.pop()
            node = self._graph.class_concepts.get(uri)
            if not node:
                continue
            for parent_uri in node.broader_uris:
                if parent_uri not in result and parent_uri in self._graph.class_concepts:
                    result.add(parent_uri)
                    queue.append(parent_uri)
        return list(result)

    def _parent_field_names(self, class_uri: str, export_set: set[str]) -> set[str]:
        """Collect field names from all ancestor classes in the export set."""
        names: set[str] = set()
        node = self._graph.class_concepts.get(class_uri)
        if not node:
            return names
        for parent_uri in node.broader_uris:
            if parent_uri in export_set:
                for spec in self.build_field_specs(parent_uri):
                    names.add(spec.field_name)
                names |= self._parent_field_names(parent_uri, export_set)
        return names

    # ── Code generation ──────────────────────────────────────────

    def _format_type(self, spec: FieldSpec) -> str:
        """Format the full type annotation for a field."""
        base = spec.python_type
        if spec.is_relationship and spec.target_class_name:
            base = spec.target_class_name

        if spec.is_list:
            return f"list[{base}]"
        if spec.is_optional:
            return f"{base} | None"
        return base

    def _format_field(self, spec: FieldSpec) -> str:
        """Format a single field line."""
        type_str = self._format_type(spec)
        desc = spec.description.replace('"', '\\"') if spec.description else ""

        if spec.is_optional or spec.is_list:
            default = "[]" if spec.is_list else "None"
            return (
                f"    {spec.field_name}: {type_str} = Field("
                f'default={default}, description="{desc}")'
            )
        return (
            f"    {spec.field_name}: {type_str} = Field("
            f'description="{desc}")'
        )

    def _generate_class(
        self,
        class_uri: str,
        export_set: set[str],
    ) -> list[str]:
        """Generate source code lines for a single model class."""
        node = self._graph.class_concepts.get(class_uri)
        if not node:
            return []

        class_name = self._class_name(class_uri)

        # Determine base class
        base = "BaseModel"
        for parent_uri in node.broader_uris:
            if parent_uri in export_set:
                base = self._class_name(parent_uri)
                break

        # Get fields, excluding those inherited via Python class hierarchy
        parent_names = self._parent_field_names(class_uri, export_set)
        all_specs = self.build_field_specs(class_uri)
        own_specs = [s for s in all_specs if s.field_name not in parent_names]

        lines: list[str] = []
        lines.append("")
        lines.append("")
        lines.append(f"class {class_name}({base}):")

        # Docstring
        definition = node.definition or node.pref_label
        lines.append(f'    """{definition}')
        lines.append("")
        lines.append(f"    FIBO URI: {class_uri}")
        lines.append(f"    Module: {node.fibo_module}")
        lines.append(f'    """')

        if own_specs:
            lines.append("")
            for spec in own_specs:
                lines.append(self._format_field(spec))
        else:
            lines.append("")
            lines.append("    pass")

        return lines

    def export(
        self,
        class_uris: list[str],
        *,
        include_ancestors: bool = True,
    ) -> str:
        """Generate complete Python source code for the given class URIs.

        Returns a runnable ``.py`` file as a string with ``BaseModel``
        imports, class definitions in topological order, and metadata.
        """
        if include_ancestors:
            class_uris = self._resolve_ancestors(class_uris)

        ordered = self.get_export_order(class_uris)
        export_set = set(ordered)

        lines: list[str] = []

        # Header
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        lines.append('"""Auto-generated FIBO Pydantic models.')
        lines.append("")
        lines.append(f"Generated from FIBO Semantic Graph on {ts}.")
        lines.append(f"Classes: {len(ordered)}")
        lines.append('"""')
        lines.append("")
        lines.append("from __future__ import annotations")
        lines.append("")
        lines.append("from pydantic import BaseModel, Field")

        # Classes
        for uri in ordered:
            lines.extend(self._generate_class(uri, export_set))

        lines.append("")
        return "\n".join(lines)

    def export_single(self, class_uri: str) -> str:
        """Generate source code for a single concept and its ancestors."""
        return self.export([class_uri], include_ancestors=True)


# ── Convenience function ─────────────────────────────────────────────


def export_pydantic_models(
    graph: FIBOSemanticGraph,
    class_uris: list[str],
    owl_enricher: OWLEnricher | None = None,
    *,
    include_ancestors: bool = True,
    include_inherited: bool = True,
) -> str:
    """Generate Pydantic BaseModel source code from a FIBO semantic graph.

    One-shot convenience function wrapping :class:`PydanticExporter`.

    Args:
        graph: The populated semantic graph.
        class_uris: URIs of ClassConcepts to export.
        owl_enricher: Optional OWL enricher for restriction data.
        include_ancestors: If True, auto-include parent classes.
        include_inherited: If True, include inherited OWL restrictions.

    Returns:
        Complete Python source code as a string.
    """
    exporter = PydanticExporter(
        graph,
        owl_enricher,
        include_inherited=include_inherited,
    )
    return exporter.export(class_uris, include_ancestors=include_ancestors)
