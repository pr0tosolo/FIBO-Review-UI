"""FIBO SKOS vocabulary parser.

Parses the FIBO SKOS vocabulary file (fibo-vP.ttl) and extracts
ClassConcepts (nodes) and PropertyConcepts (typed edges) into a
FIBOSemanticGraph.

This is distinct from the OWL parser in enrichmcp/fibo/parser.py
which handles owl:Class / owl:Restriction patterns. The SKOS vocabulary
uses skos:Concept, skos:inScheme, skos:broader, and fibo-skos:domainRelated
/ fibo-skos:rangeRelated.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from rdflib import Graph as RDFGraph
from rdflib import Namespace, URIRef
from rdflib.namespace import RDF, RDFS, SKOS

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import ClassConceptNode, PropertyConceptEdge

logger = logging.getLogger(__name__)

# FIBO-specific namespaces
FIBO_SKOS = Namespace("https://spec.edmcouncil.org/fibo/vocabulary/")
CMNS_AV = Namespace("https://www.omg.org/spec/Commons/AnnotationVocabulary/")

# URI constants
CLASS_CONCEPTS_SCHEME = FIBO_SKOS["ClassConcepts"]
PROPERTY_CONCEPTS_SCHEME = FIBO_SKOS["PropertyConcepts"]
DOMAIN_RELATED = FIBO_SKOS["domainRelated"]
RANGE_RELATED = FIBO_SKOS["rangeRelated"]

# Pattern to extract the module from a FIBO vocabulary URI
# e.g. "https://spec.edmcouncil.org/fibo/vocabulary/FND/AgentsAndPeople/People/Person"
#   -> "FND/AgentsAndPeople/People"
_MODULE_PATTERN = re.compile(
    r"https://spec\.edmcouncil\.org/fibo/vocabulary/([^/]+(?:/[^/]+)*)/[^/]+$"
)


class FIBOSKOSParser:
    """Parses fibo-vP.ttl and builds a FIBOSemanticGraph."""

    def __init__(self) -> None:
        self._rdf = RDFGraph()

    def load(
        self,
        path: str | Path,
        modules: list[str] | None = None,
    ) -> FIBOSemanticGraph:
        """Parse a FIBO SKOS vocabulary file and return a semantic graph.

        Parameters
        ----------
        path:
            Path to the Turtle (.ttl) vocabulary file.
        modules:
            Optional list of FIBO module prefixes to include
            (e.g. ``["FND", "LOAN"]``). If ``None``, all modules
            are included.

        Returns
        -------
        FIBOSemanticGraph
            The populated graph with ClassConcepts, PropertyConcepts,
            hierarchy edges, and typed property edges.
        """
        path = Path(path)
        logger.info("Parsing FIBO SKOS vocabulary from %s", path)
        self._rdf.parse(str(path), format="turtle")
        logger.info("RDF graph loaded: %d triples", len(self._rdf))

        graph = FIBOSemanticGraph()

        # Pass 1: Extract ClassConcepts
        class_count = 0
        for subject in self._rdf.subjects(SKOS.inScheme, CLASS_CONCEPTS_SCHEME):
            uri = str(subject)
            if modules and not self._in_modules(uri, modules):
                continue
            node = self._extract_class_concept(subject)
            graph.add_class_concept(node)
            class_count += 1

        logger.info("Extracted %d ClassConcepts", class_count)

        # Pass 2: Extract PropertyConcepts
        prop_count = 0
        for subject in self._rdf.subjects(SKOS.inScheme, PROPERTY_CONCEPTS_SCHEME):
            uri = str(subject)
            if modules and not self._in_modules(uri, modules):
                continue
            prop = self._extract_property_concept(subject)
            graph.add_property_concept(prop)
            prop_count += 1

        logger.info("Extracted %d PropertyConcepts", prop_count)

        # Pass 3: Build typed property edges (where both domain and range exist)
        edge_count = 0
        for prop in list(graph.property_concepts.values()):
            if not prop.has_complete_edge:
                continue

            domain = prop.domain_uri
            range_ = prop.range_uri

            # Ensure both endpoints exist as nodes (create external placeholders if needed)
            if domain not in graph.class_concepts:
                if modules and not self._in_modules(domain, modules):
                    graph.add_external_concept(domain)
                else:
                    graph.add_external_concept(domain)

            if range_ not in graph.class_concepts and range_ not in graph.external_concepts:
                graph.add_external_concept(range_)

            graph.add_property_edge(domain, range_, prop)
            edge_count += 1

        logger.info("Created %d typed property edges", edge_count)

        # Pass 4: Build hierarchy edges from broader relationships
        hierarchy_count = 0
        for uri, node in graph.class_concepts.items():
            for parent_uri in node.broader_uris:
                # Create external placeholder if parent is outside scope
                if parent_uri not in graph.class_concepts and parent_uri not in graph.external_concepts:
                    graph.add_external_concept(parent_uri)
                graph.add_hierarchy_edge(uri, parent_uri)
                hierarchy_count += 1

        # Also add hierarchy edges for PropertyConcepts
        for uri, prop in graph.property_concepts.items():
            for parent_uri in prop.broader_uris:
                if parent_uri not in graph.property_concepts:
                    continue  # Skip cross-type hierarchy
                graph.add_property_hierarchy_edge(uri, parent_uri)

        logger.info("Created %d hierarchy edges", hierarchy_count)

        return graph

    def _extract_class_concept(self, uri: URIRef) -> ClassConceptNode:
        """Extract all metadata for a ClassConcept."""
        return ClassConceptNode(
            uri=str(uri),
            pref_label=self._get_literal(uri, SKOS.prefLabel),
            definition=self._get_literal(uri, SKOS.definition),
            fibo_module=self._extract_module(str(uri)),
            broader_uris=[str(o) for o in self._rdf.objects(uri, SKOS.broader)],
            is_defined_by=self._get_uri(uri, RDFS.isDefinedBy),
            explanatory_note=self._get_literal(uri, CMNS_AV.explanatoryNote),
            abbreviation=self._get_literal(uri, CMNS_AV.abbreviation),
            adapted_from=self._get_literal(uri, CMNS_AV.adaptedFrom),
            example=self._get_literal(uri, SKOS.example),
        )

    def _extract_property_concept(self, uri: URIRef) -> PropertyConceptEdge:
        """Extract all metadata for a PropertyConcept."""
        return PropertyConceptEdge(
            uri=str(uri),
            pref_label=self._get_literal(uri, SKOS.prefLabel),
            definition=self._get_literal(uri, SKOS.definition),
            fibo_module=self._extract_module(str(uri)),
            domain_uri=self._get_uri(uri, DOMAIN_RELATED),
            range_uri=self._get_uri(uri, RANGE_RELATED),
            broader_uris=[str(o) for o in self._rdf.objects(uri, SKOS.broader)],
            is_defined_by=self._get_uri(uri, RDFS.isDefinedBy),
            explanatory_note=self._get_literal(uri, CMNS_AV.explanatoryNote),
        )

    def _get_literal(self, subject: URIRef, predicate: URIRef) -> str:
        """Get the first literal value for a predicate, or empty string."""
        for obj in self._rdf.objects(subject, predicate):
            return str(obj)
        return ""

    def _get_uri(self, subject: URIRef, predicate: URIRef) -> str | None:
        """Get the first URI value for a predicate, or None."""
        for obj in self._rdf.objects(subject, predicate):
            return str(obj)
        return None

    @staticmethod
    def _extract_module(uri: str) -> str:
        """Extract the FIBO module path from a vocabulary URI.

        Example: ``.../fibo/vocabulary/FND/AgentsAndPeople/People/Person``
        returns ``FND/AgentsAndPeople/People``.
        """
        match = _MODULE_PATTERN.match(uri)
        if match:
            return match.group(1)
        return ""

    @staticmethod
    def _in_modules(uri: str, modules: list[str]) -> bool:
        """Check if a URI belongs to any of the specified FIBO modules."""
        for mod in modules:
            if f"/fibo/vocabulary/{mod}/" in uri:
                return True
        return False
