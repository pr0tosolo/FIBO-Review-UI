"""FIBO Semantic Graph - Clean property graph from FIBO SKOS vocabulary.

Parses the FIBO SKOS vocabulary (fibo-vP.ttl) into a typed property graph
where ClassConcepts are nodes and PropertyConcepts are typed edges, with
R2RML mapping support for connecting concepts to physical data sources.
"""

from fibo_semantic_graph.models import (
    ClassConceptNode,
    ColumnMapping,
    PropertyConceptEdge,
    R2RMLMapping,
)
from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.skos_parser import FIBOSKOSParser
from fibo_semantic_graph.owl_enricher import OWLEnricher, OWLRestriction
from fibo_semantic_graph.pydantic_export import (
    PydanticExporter,
    export_pydantic_models,
)
from fibo_semantic_graph.tigergraph import (
    export_gsql_schema,
    schema_summary,
    to_edge_name,
    to_vertex_name,
)

__all__ = [
    "ClassConceptNode",
    "ColumnMapping",
    "FIBOSKOSParser",
    "FIBOSemanticGraph",
    "OWLEnricher",
    "OWLRestriction",
    "PropertyConceptEdge",
    "PydanticExporter",
    "R2RMLMapping",
    "export_gsql_schema",
    "export_pydantic_models",
    "schema_summary",
    "to_edge_name",
    "to_vertex_name",
]
