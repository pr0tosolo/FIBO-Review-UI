"""Tests for the TigerGraph GSQL DDL generator."""

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import ClassConceptNode, PropertyConceptEdge
from fibo_semantic_graph.tigergraph import (
    export_gsql_schema,
    schema_summary,
    to_edge_name,
    to_vertex_name,
)


# ── Naming tests ─────────────────────────────────────────────────────


def test_to_vertex_name_basic():
    node = ClassConceptNode(
        uri="urn:test:Person",
        pref_label="person",
        definition="a human being",
        fibo_module="TEST",
    )
    assert to_vertex_name(node) == "Person"


def test_to_vertex_name_multi_word():
    node = ClassConceptNode(
        uri="urn:test:DOB",
        pref_label="date of birth",
        definition="birth date",
        fibo_module="TEST",
    )
    assert to_vertex_name(node) == "DateOfBirth"


def test_to_vertex_name_empty_label():
    """Falls back to URI fragment when pref_label is empty."""
    node = ClassConceptNode(
        uri="urn:test:SomeThing",
        pref_label="",
        definition="placeholder",
        fibo_module="TEST",
    )
    assert to_vertex_name(node) == "Something"


def test_to_vertex_name_special_chars():
    node = ClassConceptNode(
        uri="urn:test:X",
        pref_label="e-commerce",
        definition="online sales",
        fibo_module="TEST",
    )
    name = to_vertex_name(node)
    assert re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name), f"Invalid identifier: {name}"
    assert name == "ECommerce"


def test_to_edge_name_basic():
    prop = PropertyConceptEdge(
        uri="urn:test:hasDOB",
        pref_label="has date of birth",
        definition="birth date link",
        fibo_module="TEST",
    )
    assert to_edge_name(prop) == "HAS_DATE_OF_BIRTH"


def test_to_edge_name_empty_label():
    prop = PropertyConceptEdge(
        uri="urn:test/hasValue",
        pref_label="",
        definition="some property",
        fibo_module="TEST",
    )
    assert to_edge_name(prop) == "HASVALUE"


# ── Schema structure tests ───────────────────────────────────────────


def test_export_gsql_schema_structure(sample_graph):
    gsql = export_gsql_schema(sample_graph, graph_name="TestGraph")

    assert "CREATE GRAPH TestGraph();" in gsql
    assert "USE GRAPH TestGraph;" in gsql
    assert "CREATE VERTEX Person" in gsql
    assert "CREATE VERTEX DateOfBirth" in gsql
    assert "CREATE VERTEX LegalEntity" in gsql
    assert "CREATE DIRECTED EDGE HAS_DATE_OF_BIRTH" in gsql
    assert "FROM Person" in gsql
    assert "TO DateOfBirth" in gsql
    assert "CREATE DIRECTED EDGE BROADER" in gsql
    assert 'primary_id_as_attribute="true"' in gsql


def test_export_gsql_vertex_attributes(sample_graph):
    gsql = export_gsql_schema(sample_graph)

    assert "concept_uri STRING" in gsql
    assert "pref_label STRING" in gsql
    assert "definition STRING" in gsql
    assert "fibo_module STRING" in gsql


def test_export_gsql_edge_attributes(sample_graph):
    gsql = export_gsql_schema(sample_graph)

    assert "property_uri STRING" in gsql
    assert "definition STRING" in gsql


def test_export_gsql_no_external_concept_when_empty(empty_graph):
    gsql = export_gsql_schema(empty_graph)
    assert "ExternalConcept" not in gsql


def test_export_gsql_with_mappings(sample_graph, sample_mapping):
    sample_graph.register_mapping(sample_mapping)
    gsql = export_gsql_schema(sample_graph, include_mappings=True)

    assert "CREATE VERTEX TriplesMap" in gsql
    assert "MAPPED_BY" in gsql


def test_export_gsql_without_mappings(sample_graph, sample_mapping):
    sample_graph.register_mapping(sample_mapping)
    gsql = export_gsql_schema(sample_graph, include_mappings=False)

    assert "TriplesMap" not in gsql


# ── Deduplication tests ──────────────────────────────────────────────


def test_name_collision_deduplication():
    graph = FIBOSemanticGraph()
    node1 = ClassConceptNode(
        uri="urn:test:Date1",
        pref_label="date",
        definition="a calendar date",
        fibo_module="MOD1",
    )
    node2 = ClassConceptNode(
        uri="urn:test:Date2",
        pref_label="date",
        definition="a different date concept",
        fibo_module="MOD2",
    )
    graph.add_class_concept(node1)
    graph.add_class_concept(node2)

    gsql = export_gsql_schema(graph)
    # One should be "Date", the other "Date_2"
    assert "CREATE VERTEX Date " in gsql or "CREATE VERTEX Date\n" in gsql
    assert "Date_2" in gsql


# ── Schema summary tests ─────────────────────────────────────────────


def test_schema_summary(sample_graph):
    summary = schema_summary(sample_graph)

    assert "Vertex types:" in summary
    assert "Edge types:" in summary
    assert "3" in summary  # 3 ClassConcepts
    assert "Person" in summary


# ── FIBO integration tests ───────────────────────────────────────────


def test_export_fibo_graph(fibo_graph):
    gsql = export_gsql_schema(fibo_graph, graph_name="FIBO_FND_LOAN")

    assert "CREATE GRAPH FIBO_FND_LOAN();" in gsql
    # Should have hundreds of vertex types
    vertex_count = gsql.count("CREATE VERTEX")
    assert vertex_count > 400, f"Expected 400+ vertices, got {vertex_count}"
    # Should have property edge types
    edge_count = gsql.count("CREATE DIRECTED EDGE")
    assert edge_count > 50, f"Expected 50+ edges, got {edge_count}"
    # Known concepts should appear
    assert "Person" in gsql
    assert "BROADER" in gsql


def test_schema_summary_fibo(fibo_graph):
    summary = schema_summary(fibo_graph)

    assert "Vertex types:" in summary
    assert "Edge types:" in summary


# import needed for the special chars test
import re
