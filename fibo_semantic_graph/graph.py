"""FIBO Semantic Graph -- NetworkX-based property graph.

Wraps a NetworkX MultiDiGraph with typed nodes and edges representing
the FIBO ontology structure:
- ClassConcept nodes (things/entities)
- PropertyConcept typed edges (relationships between ClassConcepts)
- Hierarchy edges (broader/narrower)
- R2RML mapping nodes (connecting concepts to physical data)
"""

from __future__ import annotations

import logging
import pickle
from pathlib import Path
from typing import Any

import networkx as nx

from fibo_semantic_graph.models import (
    ClassConceptNode,
    ColumnMapping,
    PropertyConceptEdge,
    R2RMLMapping,
)

logger = logging.getLogger(__name__)


class FIBOSemanticGraph:
    """A typed property graph built from the FIBO SKOS vocabulary.

    Nodes are ClassConcepts (entity types). Typed edges are
    PropertyConcepts (relationships). The graph also stores
    R2RML mappings that connect concepts to physical data sources.
    """

    def __init__(self) -> None:
        self.nx_graph = nx.MultiDiGraph()

        # Lookup indexes
        self.class_concepts: dict[str, ClassConceptNode] = {}
        self.property_concepts: dict[str, PropertyConceptEdge] = {}
        self.external_concepts: set[str] = set()
        self.mappings: dict[str, R2RMLMapping] = {}

    # ── ClassConcept operations ──────────────────────────────────────

    def add_class_concept(self, node: ClassConceptNode) -> None:
        """Add a ClassConcept as a node in the graph."""
        self.class_concepts[node.uri] = node
        self.nx_graph.add_node(
            node.uri,
            node_type="ClassConcept",
            pref_label=node.pref_label,
            definition=node.definition,
            fibo_module=node.fibo_module,
            explanatory_note=node.explanatory_note,
            abbreviation=node.abbreviation,
            is_defined_by=node.is_defined_by,
        )

    def add_external_concept(self, uri: str) -> None:
        """Add a placeholder node for a concept outside the filtered scope."""
        if uri in self.nx_graph:
            return
        self.external_concepts.add(uri)
        # Extract a label from the URI fragment
        label = uri.rsplit("/", 1)[-1] if "/" in uri else uri
        self.nx_graph.add_node(
            uri,
            node_type="ExternalConcept",
            pref_label=label,
            definition="",
            fibo_module="",
        )

    # ── PropertyConcept operations ───────────────────────────────────

    def add_property_concept(self, prop: PropertyConceptEdge) -> None:
        """Register a PropertyConcept in the lookup index."""
        self.property_concepts[prop.uri] = prop

    def add_property_edge(
        self,
        domain_uri: str,
        range_uri: str,
        prop: PropertyConceptEdge,
    ) -> None:
        """Add a typed property edge between two ClassConcepts."""
        self.nx_graph.add_edge(
            domain_uri,
            range_uri,
            key=prop.uri,
            edge_type="property",
            pref_label=prop.pref_label,
            definition=prop.definition,
            property_uri=prop.uri,
            fibo_module=prop.fibo_module,
        )

    # ── Hierarchy operations ─────────────────────────────────────────

    def add_hierarchy_edge(self, child_uri: str, parent_uri: str) -> None:
        """Add a broader (parent-child) hierarchy edge."""
        self.nx_graph.add_edge(
            child_uri,
            parent_uri,
            key=f"broader:{child_uri}->{parent_uri}",
            edge_type="broader",
        )

    def add_property_hierarchy_edge(
        self, child_uri: str, parent_uri: str
    ) -> None:
        """Add a broader edge between two PropertyConcepts.

        These are stored on the property concept nodes, not on
        ClassConcept edges, since PropertyConcepts may not have
        domain/range endpoints.
        """
        # Store in the property_concepts dict only (not as graph edges)
        pass  # hierarchy is already captured in broader_uris

    # ── R2RML Mapping operations ─────────────────────────────────────

    def register_mapping(self, mapping: R2RMLMapping) -> None:
        """Register an R2RML mapping, adding TriplesMap and ColumnMapping nodes."""
        self.mappings[mapping.triples_map_uri] = mapping

        # Add TriplesMap node
        self.nx_graph.add_node(
            mapping.triples_map_uri,
            node_type="TriplesMap",
            label=mapping.label,
            source_type=mapping.source_type,
            connection_string=mapping.connection_string,
            sql_query=mapping.sql_query,
            endpoint_url=mapping.endpoint_url,
            sla_ms=mapping.sla_ms,
            latency_class=mapping.latency_class,
        )

        # Connect ClassConcept -> TriplesMap
        self.nx_graph.add_edge(
            mapping.subject_class_uri,
            mapping.triples_map_uri,
            key=f"mapped_by:{mapping.triples_map_uri}",
            edge_type="mapped_by",
        )

        # Add ColumnMapping nodes and edges
        for cm in mapping.column_mappings:
            cm_node_id = f"{mapping.triples_map_uri}#col:{cm.column_name}"
            self.nx_graph.add_node(
                cm_node_id,
                node_type="ColumnMapping",
                column_name=cm.column_name,
                datatype=cm.datatype,
                property_concept_uri=cm.property_concept_uri,
                is_foreign_key=cm.is_foreign_key,
            )

            # TriplesMap -> ColumnMapping
            self.nx_graph.add_edge(
                mapping.triples_map_uri,
                cm_node_id,
                key=f"has_column:{cm.column_name}",
                edge_type="has_column_mapping",
            )

            # PropertyConcept -> ColumnMapping (if the property exists in graph)
            if cm.property_concept_uri in self.property_concepts:
                self.nx_graph.add_edge(
                    cm.property_concept_uri,
                    cm_node_id,
                    key=f"resolved_by:{cm_node_id}",
                    edge_type="resolved_by",
                )

    # ── Query helpers ────────────────────────────────────────────────

    def get_properties_of(self, class_uri: str) -> list[dict[str, Any]]:
        """Get all outgoing PropertyConcept edges from a ClassConcept.

        Returns a list of dicts with the property metadata and target concept.
        """
        results = []
        for _, target, key, data in self.nx_graph.out_edges(
            class_uri, keys=True, data=True
        ):
            if data.get("edge_type") == "property":
                target_label = self.nx_graph.nodes[target].get("pref_label", "")
                results.append(
                    {
                        "property_uri": data["property_uri"],
                        "pref_label": data["pref_label"],
                        "definition": data["definition"],
                        "target_uri": target,
                        "target_label": target_label,
                    }
                )
        return results

    def get_incoming_properties(self, class_uri: str) -> list[dict[str, Any]]:
        """Get all PropertyConcept edges pointing TO this ClassConcept."""
        results = []
        for source, _, key, data in self.nx_graph.in_edges(
            class_uri, keys=True, data=True
        ):
            if data.get("edge_type") == "property":
                source_label = self.nx_graph.nodes[source].get("pref_label", "")
                results.append(
                    {
                        "property_uri": data["property_uri"],
                        "pref_label": data["pref_label"],
                        "source_uri": source,
                        "source_label": source_label,
                    }
                )
        return results

    def get_hierarchy(self, class_uri: str) -> dict[str, list[str]]:
        """Get parent and child concepts in the broader hierarchy."""
        parents = []
        children = []

        for _, target, data in self.nx_graph.out_edges(class_uri, data=True):
            if data.get("edge_type") == "broader":
                parents.append(target)

        for source, _, data in self.nx_graph.in_edges(class_uri, data=True):
            if data.get("edge_type") == "broader":
                children.append(source)

        return {"parents": parents, "children": children}

    def get_mappings_for(self, class_uri: str) -> list[R2RMLMapping]:
        """Get all R2RML mappings connected to a ClassConcept."""
        results = []
        for _, target, data in self.nx_graph.out_edges(class_uri, data=True):
            if data.get("edge_type") == "mapped_by":
                if target in self.mappings:
                    results.append(self.mappings[target])
        return results

    # ── Validation ───────────────────────────────────────────────────

    def validate(self) -> dict[str, Any]:
        """Validate the graph and return statistics."""
        G = self.nx_graph

        # Count edges by type
        property_edges = 0
        hierarchy_edges = 0
        mapping_edges = 0
        for _, _, data in G.edges(data=True):
            etype = data.get("edge_type", "")
            if etype == "property":
                property_edges += 1
            elif etype == "broader":
                hierarchy_edges += 1
            elif etype == "mapped_by":
                mapping_edges += 1

        # Count dangling properties (no complete edge)
        dangling = sum(
            1
            for p in self.property_concepts.values()
            if not p.has_complete_edge
        )

        # Check referential integrity
        broken_refs = []
        for prop in self.property_concepts.values():
            if prop.domain_uri and prop.domain_uri not in G:
                broken_refs.append(("domain", prop.uri, prop.domain_uri))
            if prop.range_uri and prop.range_uri not in G:
                broken_refs.append(("range", prop.uri, prop.range_uri))

        stats = {
            "class_concepts": len(self.class_concepts),
            "property_concepts": len(self.property_concepts),
            "external_concepts": len(self.external_concepts),
            "total_nodes": G.number_of_nodes(),
            "property_edges": property_edges,
            "hierarchy_edges": hierarchy_edges,
            "mapping_edges": mapping_edges,
            "total_edges": G.number_of_edges(),
            "dangling_properties": dangling,
            "r2rml_mappings": len(self.mappings),
            "broken_references": len(broken_refs),
            "connected_components": nx.number_weakly_connected_components(G),
        }

        if broken_refs:
            stats["broken_reference_details"] = broken_refs[:10]

        return stats

    def summary(self) -> str:
        """Return a human-readable summary of the graph."""
        stats = self.validate()
        lines = [
            "FIBO Semantic Graph Summary",
            "=" * 40,
            f"ClassConcepts (nodes):     {stats['class_concepts']}",
            f"PropertyConcepts:          {stats['property_concepts']}",
            f"  Complete edges:          {stats['property_edges']}",
            f"  Dangling (no edge):      {stats['dangling_properties']}",
            f"External placeholders:     {stats['external_concepts']}",
            f"Hierarchy edges:           {stats['hierarchy_edges']}",
            f"R2RML mappings:            {stats['r2rml_mappings']}",
            f"Total nodes:               {stats['total_nodes']}",
            f"Total edges:               {stats['total_edges']}",
            f"Connected components:       {stats['connected_components']}",
            f"Broken references:         {stats['broken_references']}",
        ]
        return "\n".join(lines)

    # ── Serialization ────────────────────────────────────────────────

    def serialize(self, path: str | Path) -> None:
        """Serialize the graph to a pickle file for fast reload."""
        path = Path(path)
        data = {
            "nx_graph": self.nx_graph,
            "class_concepts": self.class_concepts,
            "property_concepts": self.property_concepts,
            "external_concepts": self.external_concepts,
            "mappings": self.mappings,
        }
        with open(path, "wb") as f:
            pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
        logger.info("Graph serialized to %s", path)

    @classmethod
    def deserialize(cls, path: str | Path) -> FIBOSemanticGraph:
        """Load a graph from a pickle file."""
        path = Path(path)
        with open(path, "rb") as f:
            data = pickle.load(f)

        graph = cls()
        graph.nx_graph = data["nx_graph"]
        graph.class_concepts = data["class_concepts"]
        graph.property_concepts = data["property_concepts"]
        graph.external_concepts = data["external_concepts"]
        graph.mappings = data.get("mappings", {})
        logger.info("Graph deserialized from %s", path)
        return graph
