"""R2RML mapping registry for the FIBO Semantic Graph.

Manages R2RML mappings that connect FIBO ClassConcepts to physical
data sources. Supports:
- Registering mappings from YAML config files
- Exporting mappings as W3C R2RML Turtle (for morph-kgc compatibility)
- Querying mappings connected to a concept
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import ColumnMapping, R2RMLMapping

logger = logging.getLogger(__name__)


def load_mapping_from_yaml(path: str | Path) -> R2RMLMapping:
    """Load a single R2RML mapping from a YAML config file.

    Expected YAML structure::

        triples_map_uri: "urn:mapping:card-accounts"
        label: "Credit Card Account Mapping"
        source_type: duckdb
        connection_string: "path/to/db.duckdb"
        sql_query: "SELECT * FROM cards WHERE id = :id"
        subject_class_uri: "https://spec.edmcouncil.org/fibo/vocabulary/..."
        subject_template: "urn:fibo:card:{id}"
        sla_ms: 100
        latency_class: hot
        column_mappings:
          - property_concept_uri: "https://spec.edmcouncil.org/fibo/vocabulary/..."
            column_name: "cvv_code"
            datatype: "xsd:string"
    """
    path = Path(path)
    with open(path) as f:
        data = yaml.safe_load(f)

    column_mappings = []
    for cm_data in data.get("column_mappings", []):
        column_mappings.append(
            ColumnMapping(
                property_concept_uri=cm_data["property_concept_uri"],
                column_name=cm_data["column_name"],
                datatype=cm_data.get("datatype"),
                is_foreign_key=cm_data.get("is_foreign_key", False),
                parent_triples_map_uri=cm_data.get("parent_triples_map_uri"),
                join_column=cm_data.get("join_column"),
            )
        )

    return R2RMLMapping(
        triples_map_uri=data["triples_map_uri"],
        label=data["label"],
        source_type=data["source_type"],
        subject_class_uri=data["subject_class_uri"],
        sql_query=data.get("sql_query"),
        connection_string=data.get("connection_string"),
        endpoint_url=data.get("endpoint_url"),
        column_mappings=column_mappings,
        subject_template=data.get("subject_template"),
        sla_ms=data.get("sla_ms"),
        latency_class=data.get("latency_class"),
    )


def load_mappings_from_directory(
    graph: FIBOSemanticGraph,
    directory: str | Path,
) -> int:
    """Load all YAML mapping files from a directory and register them.

    Returns the number of mappings loaded.
    """
    directory = Path(directory)
    count = 0
    for yaml_path in sorted(directory.glob("*.yaml")):
        mapping = load_mapping_from_yaml(yaml_path)
        graph.register_mapping(mapping)
        logger.info("Registered mapping: %s from %s", mapping.label, yaml_path.name)
        count += 1
    return count


def export_r2rml_turtle(
    graph: FIBOSemanticGraph,
    triples_map_uri: str,
) -> str:
    """Export a TriplesMap as standard W3C R2RML Turtle.

    The output is compatible with morph-kgc and other R2RML processors.
    """
    mapping = graph.mappings.get(triples_map_uri)
    if not mapping:
        raise ValueError(f"TriplesMap not found: {triples_map_uri}")

    lines = [
        "@prefix rr:   <http://www.w3.org/ns/r2rml#> .",
        "@prefix rml:  <http://semweb.mmlab.be/ns/rml#> .",
        "@prefix ql:   <http://semweb.mmlab.be/ns/ql#> .",
        "@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .",
        "@prefix fibo: <https://spec.edmcouncil.org/fibo/vocabulary/> .",
        "",
        f"<{mapping.triples_map_uri}> a rr:TriplesMap ;",
    ]

    # Logical Table / Logical Source
    if mapping.source_type in ("duckdb", "postgresql", "mysql", "snowflake"):
        lines.append(f"  rr:logicalTable [")
        if mapping.sql_query:
            # Escape the SQL query for Turtle
            escaped_sql = mapping.sql_query.replace('"', '\\"')
            lines.append(f'    rr:sqlQuery "{escaped_sql}" ;')
        lines.append(f"  ] ;")
    elif mapping.source_type == "api":
        lines.append(f"  rml:logicalSource [")
        lines.append(f'    rml:source "{mapping.endpoint_url}" ;')
        lines.append(f"    rml:referenceFormulation ql:JSONPath ;")
        lines.append(f"  ] ;")

    # Subject Map
    lines.append(f"  rr:subjectMap [")
    if mapping.subject_template:
        lines.append(f'    rr:template "{mapping.subject_template}" ;')
    lines.append(f"    rr:class <{mapping.subject_class_uri}>")
    lines.append(f"  ] ;")

    # Predicate-Object Maps
    for i, cm in enumerate(mapping.column_mappings):
        is_last = i == len(mapping.column_mappings) - 1
        ending = " ." if is_last else " ;"

        lines.append(f"  rr:predicateObjectMap [")
        lines.append(f"    rr:predicate <{cm.property_concept_uri}> ;")

        if cm.is_foreign_key and cm.parent_triples_map_uri:
            lines.append(f"    rr:objectMap [")
            lines.append(
                f"      rr:parentTriplesMap <{cm.parent_triples_map_uri}> ;"
            )
            if cm.join_column:
                lines.append(f"      rr:joinCondition [")
                lines.append(f'        rr:child "{cm.column_name}" ;')
                lines.append(f'        rr:parent "{cm.join_column}"')
                lines.append(f"      ]")
            lines.append(f"    ]")
        else:
            dt = cm.datatype or "xsd:string"
            # Resolve xsd: prefix
            if dt.startswith("xsd:"):
                dt_uri = f"http://www.w3.org/2001/XMLSchema#{dt[4:]}"
            else:
                dt_uri = dt
            lines.append(f'    rr:objectMap [ rr:column "{cm.column_name}" ;')
            lines.append(f"                   rr:datatype <{dt_uri}> ]")

        lines.append(f"  ]{ending}")

    return "\n".join(lines)


def mapping_summary(mapping: R2RMLMapping) -> str:
    """Return a human-readable summary of a mapping."""
    lines = [
        f"Mapping: {mapping.label}",
        f"  URI:        {mapping.triples_map_uri}",
        f"  Source:     {mapping.source_type}",
        f"  Class:      {mapping.subject_class_uri.rsplit('/', 1)[-1]}",
        f"  SQL:        {mapping.sql_query or 'N/A'}",
        f"  Columns:    {len(mapping.column_mappings)}",
    ]
    for cm in mapping.column_mappings:
        prop_label = cm.property_concept_uri.rsplit("/", 1)[-1]
        lines.append(f"    {cm.column_name} -> {prop_label} ({cm.datatype or 'string'})")
    return "\n".join(lines)
