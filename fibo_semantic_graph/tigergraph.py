"""TigerGraph GSQL DDL generator for the FIBO Semantic Graph.

Generates TigerGraph schema definitions (CREATE VERTEX, CREATE DIRECTED EDGE)
from the FIBO semantic graph. Each ClassConcept becomes a vertex type and
each PropertyConcept with complete domain/range becomes a directed edge type.

Follows the same module-level function pattern as r2rml_registry.py.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import ClassConceptNode, PropertyConceptEdge

logger = logging.getLogger(__name__)


# ── Private helpers ──────────────────────────────────────────────────


def _sanitize_identifier(text: str) -> str:
    """Remove characters that are not valid in GSQL identifiers.

    Keeps only ``[a-zA-Z0-9_]``.  If the result starts with a digit,
    prefix with ``_``.
    """
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "", text)
    if cleaned and cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return cleaned


def _label_to_pascal(label: str) -> str:
    """Convert a FIBO pref_label to PascalCase.

    Examples::

        'person'          -> 'Person'
        'date of birth'   -> 'DateOfBirth'
        'e-commerce'      -> 'ECommerce'
    """
    # Split on whitespace and hyphens, title-case each word
    words = re.split(r"[\s\-]+", label.strip())
    pascal = "".join(w.capitalize() for w in words if w)
    return _sanitize_identifier(pascal) or "Unknown"


def _label_to_upper_snake(label: str) -> str:
    """Convert a FIBO pref_label to UPPER_SNAKE_CASE.

    Examples::

        'has date of birth'           -> 'HAS_DATE_OF_BIRTH'
        'has card verification code'  -> 'HAS_CARD_VERIFICATION_CODE'
    """
    words = re.split(r"[\s\-]+", label.strip())
    upper = "_".join(w.upper() for w in words if w)
    return _sanitize_identifier(upper) or "UNKNOWN_EDGE"


def _uri_fragment(uri: str) -> str:
    """Extract the last path segment from a URI as a fallback label.

    Handles both ``/``-separated (HTTP URIs) and ``:``-separated (URN) schemes.
    """
    if "/" in uri:
        return uri.rsplit("/", 1)[-1]
    if ":" in uri:
        return uri.rsplit(":", 1)[-1]
    return uri


def _build_name_registry(
    graph: FIBOSemanticGraph,
) -> dict[str, Any]:
    """Build a deduplicated mapping from FIBO URIs to GSQL identifiers.

    Returns a dict with keys:

    - ``uri_to_vertex``: ``{concept_uri: gsql_vertex_name}``
    - ``uri_to_edge``: ``{property_uri: gsql_edge_name}``
    - ``collisions``: list of ``(gsql_name, uri_kept, uri_renamed)`` tuples
    """
    uri_to_vertex: dict[str, str] = {}
    vertex_to_uri: dict[str, str] = {}
    collisions: list[tuple[str, str, str]] = []

    # Register ClassConcepts
    for uri, node in sorted(graph.class_concepts.items()):
        base = to_vertex_name(node)
        name = base
        n = 2
        while name in vertex_to_uri:
            collisions.append((base, vertex_to_uri[base], uri))
            name = f"{base}_{n}"
            n += 1
        vertex_to_uri[name] = uri
        uri_to_vertex[uri] = name

    # Register ExternalConcepts under the generic "ExternalConcept" type
    for ext_uri in graph.external_concepts:
        uri_to_vertex[ext_uri] = "ExternalConcept"

    # Register PropertyConcept edge names
    uri_to_edge: dict[str, str] = {}
    edge_to_uri: dict[str, str] = {}

    for uri, prop in sorted(graph.property_concepts.items()):
        if not prop.has_complete_edge:
            continue
        base = to_edge_name(prop)
        name = base
        n = 2
        while name in edge_to_uri:
            collisions.append((base, edge_to_uri[base], uri))
            name = f"{base}_{n}"
            n += 1
        edge_to_uri[name] = uri
        uri_to_edge[uri] = name

    return {
        "uri_to_vertex": uri_to_vertex,
        "uri_to_edge": uri_to_edge,
        "collisions": collisions,
    }


# ── Public API ───────────────────────────────────────────────────────


def to_vertex_name(node: ClassConceptNode) -> str:
    """Convert a ClassConceptNode to a PascalCase GSQL vertex type name.

    Uses ``pref_label`` when available, falls back to the URI fragment.
    """
    label = node.pref_label.strip() if node.pref_label else ""
    if label:
        return _label_to_pascal(label)
    return _label_to_pascal(_uri_fragment(node.uri))


def to_edge_name(prop: PropertyConceptEdge) -> str:
    """Convert a PropertyConceptEdge to an UPPER_SNAKE_CASE GSQL edge type name.

    Uses ``pref_label`` when available, falls back to the URI fragment.
    """
    label = prop.pref_label.strip() if prop.pref_label else ""
    if label:
        return _label_to_upper_snake(label)
    return _label_to_upper_snake(_uri_fragment(prop.uri))


def export_gsql_schema(
    graph: FIBOSemanticGraph,
    graph_name: str = "FIBOGraph",
    include_mappings: bool = False,
) -> str:
    """Generate a complete TigerGraph GSQL DDL schema from a FIBOSemanticGraph.

    Produces:

    - One ``CREATE VERTEX`` per ClassConcept (PascalCase name)
    - One generic ``ExternalConcept`` vertex for placeholder nodes
    - One ``CREATE DIRECTED EDGE`` per PropertyConcept with complete edge
    - A ``BROADER`` directed edge for hierarchy relationships
    - Optionally: ``TriplesMap`` vertex and ``MAPPED_BY`` edge for R2RML

    Args:
        graph: The populated FIBOSemanticGraph.
        graph_name: Name for the TigerGraph graph.
        include_mappings: If True, emit TriplesMap / MAPPED_BY schema.

    Returns:
        The complete GSQL DDL as a string.
    """
    registry = _build_name_registry(graph)
    uri_to_vertex = registry["uri_to_vertex"]
    uri_to_edge = registry["uri_to_edge"]

    # Count edges for header
    property_edge_count = sum(
        1 for p in graph.property_concepts.values() if p.has_complete_edge
    )
    hierarchy_edge_count = sum(
        1
        for _, _, data in graph.nx_graph.edges(data=True)
        if data.get("edge_type") == "broader"
    )

    lines: list[str] = []

    # ── Header ────────────────────────────────────────────────────
    lines.append("-- TigerGraph GSQL DDL generated from FIBO Semantic Graph")
    lines.append(f"-- Graph: {graph_name}")
    lines.append(
        f"-- Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
    )
    lines.append(
        f"-- ClassConcepts: {len(graph.class_concepts)}"
        f" | PropertyEdges: {property_edge_count}"
        f" | Hierarchy edges: {hierarchy_edge_count}"
    )
    lines.append("")

    # ── 1. Create Graph ───────────────────────────────────────────
    lines.append("-- " + "=" * 78)
    lines.append("-- 1. Create Graph")
    lines.append("-- " + "=" * 78)
    lines.append(f"CREATE GRAPH {graph_name}();")
    lines.append(f"USE GRAPH {graph_name};")
    lines.append("")

    # ── 2. Vertex Types ──────────────────────────────────────────
    lines.append("-- " + "=" * 78)
    lines.append("-- 2. Vertex Types -- ClassConcepts")
    lines.append("-- " + "=" * 78)
    lines.append("")

    # Group by module for readability
    by_module: dict[str, list[ClassConceptNode]] = {}
    for node in graph.class_concepts.values():
        by_module.setdefault(node.fibo_module, []).append(node)

    for module in sorted(by_module):
        lines.append(f"-- Module: {module or '(none)'}")
        lines.append("-- " + "-" * 78)
        for node in sorted(by_module[module], key=lambda n: n.uri):
            vname = uri_to_vertex[node.uri]
            lines.append(f"-- URI: {node.uri}")
            lines.append(f"CREATE VERTEX {vname} (")
            lines.append("    PRIMARY_ID concept_uri STRING,")
            lines.append("    pref_label STRING,")
            lines.append("    definition STRING,")
            lines.append("    fibo_module STRING")
            lines.append(') WITH primary_id_as_attribute="true";')
            lines.append("")

    # ── 3. ExternalConcept placeholder ────────────────────────────
    if graph.external_concepts:
        lines.append("-- " + "=" * 78)
        lines.append("-- 3. External Concept Placeholder")
        lines.append("-- " + "=" * 78)
        lines.append("")
        lines.append("CREATE VERTEX ExternalConcept (")
        lines.append("    PRIMARY_ID concept_uri STRING,")
        lines.append("    pref_label STRING")
        lines.append(') WITH primary_id_as_attribute="true";')
        lines.append("")

    # ── 4. Edge Types -- PropertyConcepts ─────────────────────────
    lines.append("-- " + "=" * 78)
    lines.append("-- 4. Edge Types -- PropertyConcepts")
    lines.append("-- " + "=" * 78)
    lines.append("")

    for uri, prop in sorted(graph.property_concepts.items()):
        if not prop.has_complete_edge:
            continue
        ename = uri_to_edge[uri]
        from_name = uri_to_vertex.get(prop.domain_uri, "ExternalConcept")
        to_name = uri_to_vertex.get(prop.range_uri, "ExternalConcept")
        lines.append(f"-- [{prop.fibo_module}] {uri}")
        lines.append(f"CREATE DIRECTED EDGE {ename} (")
        lines.append(f"    FROM {from_name}, TO {to_name},")
        lines.append("    property_uri STRING,")
        lines.append("    definition STRING")
        lines.append(");")
        lines.append("")

    # ── 5. Hierarchy Edge ─────────────────────────────────────────
    lines.append("-- " + "=" * 78)
    lines.append("-- 5. Hierarchy Edge")
    lines.append("-- " + "=" * 78)
    lines.append("")
    lines.append("CREATE DIRECTED EDGE BROADER (FROM *, TO *);")
    lines.append("")

    # ── 6. Optional: R2RML Mapping Schema ─────────────────────────
    if include_mappings and graph.mappings:
        lines.append("-- " + "=" * 78)
        lines.append("-- 6. R2RML Mapping Schema")
        lines.append("-- " + "=" * 78)
        lines.append("")
        lines.append("CREATE VERTEX TriplesMap (")
        lines.append("    PRIMARY_ID triples_map_uri STRING,")
        lines.append("    label STRING,")
        lines.append("    source_type STRING,")
        lines.append("    sql_query STRING")
        lines.append(') WITH primary_id_as_attribute="true";')
        lines.append("")
        lines.append("CREATE DIRECTED EDGE MAPPED_BY (FROM *, TO TriplesMap);")
        lines.append("")

    return "\n".join(lines)


def schema_summary(graph: FIBOSemanticGraph) -> str:
    """Return a human-readable summary of the GSQL schema that would be generated.

    Reports vertex/edge counts, name collisions, and a sample of names.
    """
    registry = _build_name_registry(graph)
    uri_to_vertex = registry["uri_to_vertex"]
    uri_to_edge = registry["uri_to_edge"]
    collisions = registry["collisions"]

    # Deduplicated vertex names (excluding ExternalConcept entries)
    vertex_names = sorted(
        {v for u, v in uri_to_vertex.items() if v != "ExternalConcept"}
    )
    edge_names = sorted(set(uri_to_edge.values()))

    lines = [
        "GSQL Schema Summary",
        "=" * 40,
        f"Vertex types:          {len(vertex_names)}",
        f"Edge types:            {len(edge_names)}",
        f"External concepts:     {len(graph.external_concepts)}",
        f"R2RML mappings:        {len(graph.mappings)}",
        f"Name collisions:       {len(collisions)}",
    ]

    if collisions:
        lines.append("")
        lines.append("Collisions (first 10):")
        for gsql_name, uri1, uri2 in collisions[:10]:
            lines.append(f"  {gsql_name}: {uri1} vs {uri2}")

    if vertex_names:
        lines.append("")
        lines.append(f"Sample vertices (first 10 of {len(vertex_names)}):")
        for name in vertex_names[:10]:
            lines.append(f"  {name}")

    if edge_names:
        lines.append("")
        lines.append(f"Sample edges (first 10 of {len(edge_names)}):")
        for name in edge_names[:10]:
            lines.append(f"  {name}")

    return "\n".join(lines)
