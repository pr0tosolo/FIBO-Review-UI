"""Shared fixtures for the FIBO Semantic Graph test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure the package is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import (
    ClassConceptNode,
    ColumnMapping,
    PropertyConceptEdge,
    R2RMLMapping,
)
from fibo_semantic_graph.skos_parser import FIBOSKOSParser

FIBO_TTL = Path(__file__).resolve().parents[2] / "fiboOntology" / "fibo-vP.ttl"


@pytest.fixture
def empty_graph() -> FIBOSemanticGraph:
    """An empty semantic graph."""
    return FIBOSemanticGraph()


@pytest.fixture
def sample_graph() -> FIBOSemanticGraph:
    """A small hand-built graph for unit testing (no TTL parsing needed)."""
    graph = FIBOSemanticGraph()

    # Add ClassConcepts
    person = ClassConceptNode(
        uri="urn:test:Person",
        pref_label="person",
        definition="an individual human being",
        fibo_module="FND/AgentsAndPeople/People",
        broader_uris=["urn:test:LegalEntity"],
    )
    date_of_birth = ClassConceptNode(
        uri="urn:test:DateOfBirth",
        pref_label="date of birth",
        definition="the date on which a person was born",
        fibo_module="FND/AgentsAndPeople/People",
    )
    legal_entity = ClassConceptNode(
        uri="urn:test:LegalEntity",
        pref_label="legal entity",
        definition="an entity that has legal standing",
        fibo_module="FND/AgentsAndPeople/Agents",
    )

    graph.add_class_concept(person)
    graph.add_class_concept(date_of_birth)
    graph.add_class_concept(legal_entity)

    # Add PropertyConcept
    has_dob = PropertyConceptEdge(
        uri="urn:test:hasDateOfBirth",
        pref_label="has date of birth",
        definition="identifies the date on which an individual was born",
        fibo_module="FND/AgentsAndPeople/People",
        domain_uri="urn:test:Person",
        range_uri="urn:test:DateOfBirth",
    )
    graph.add_property_concept(has_dob)
    graph.add_property_edge("urn:test:Person", "urn:test:DateOfBirth", has_dob)

    # Add hierarchy
    graph.add_hierarchy_edge("urn:test:Person", "urn:test:LegalEntity")

    return graph


@pytest.fixture
def fibo_graph() -> FIBOSemanticGraph:
    """Graph parsed from the real FIBO vocabulary (FND+LOAN subset).

    Skipped if the TTL file is not available.
    """
    if not FIBO_TTL.exists():
        pytest.skip(f"FIBO TTL not found at {FIBO_TTL}")
    parser = FIBOSKOSParser()
    return parser.load(str(FIBO_TTL), modules=["FND", "LOAN"])


@pytest.fixture
def sample_mapping() -> R2RMLMapping:
    """A sample R2RML mapping for testing."""
    return R2RMLMapping(
        triples_map_uri="urn:mapping:test-person",
        label="Test Person Mapping",
        source_type="duckdb",
        subject_class_uri="urn:test:Person",
        sql_query="SELECT * FROM customers WHERE id = :id",
        connection_string=":memory:",
        column_mappings=[
            ColumnMapping(
                property_concept_uri="urn:test:hasDateOfBirth",
                column_name="date_of_birth",
                datatype="xsd:date",
            ),
        ],
        subject_template="urn:fibo:person:{id}",
        sla_ms=50,
        latency_class="hot",
    )
