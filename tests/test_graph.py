"""Tests for FIBOSemanticGraph."""

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import ClassConceptNode, PropertyConceptEdge


def test_add_class_concept(empty_graph: FIBOSemanticGraph):
    node = ClassConceptNode(
        uri="urn:test:Foo",
        pref_label="foo",
        definition="a foo thing",
        fibo_module="TEST",
    )
    empty_graph.add_class_concept(node)
    assert "urn:test:Foo" in empty_graph.class_concepts
    assert empty_graph.nx_graph.nodes["urn:test:Foo"]["pref_label"] == "foo"
    assert empty_graph.nx_graph.nodes["urn:test:Foo"]["node_type"] == "ClassConcept"


def test_add_property_edge(sample_graph: FIBOSemanticGraph):
    props = sample_graph.get_properties_of("urn:test:Person")
    assert len(props) == 1
    assert props[0]["pref_label"] == "has date of birth"
    assert props[0]["target_uri"] == "urn:test:DateOfBirth"


def test_incoming_properties(sample_graph: FIBOSemanticGraph):
    incoming = sample_graph.get_incoming_properties("urn:test:DateOfBirth")
    assert len(incoming) == 1
    assert incoming[0]["pref_label"] == "has date of birth"
    assert incoming[0]["source_uri"] == "urn:test:Person"


def test_hierarchy(sample_graph: FIBOSemanticGraph):
    hierarchy = sample_graph.get_hierarchy("urn:test:Person")
    assert "urn:test:LegalEntity" in hierarchy["parents"]

    hierarchy_parent = sample_graph.get_hierarchy("urn:test:LegalEntity")
    assert "urn:test:Person" in hierarchy_parent["children"]


def test_validate_counts(sample_graph: FIBOSemanticGraph):
    stats = sample_graph.validate()
    assert stats["class_concepts"] == 3
    assert stats["property_concepts"] == 1
    assert stats["property_edges"] == 1
    assert stats["hierarchy_edges"] == 1
    assert stats["broken_references"] == 0


def test_register_mapping(sample_graph, sample_mapping):
    sample_graph.register_mapping(sample_mapping)
    assert "urn:mapping:test-person" in sample_graph.mappings

    mappings = sample_graph.get_mappings_for("urn:test:Person")
    assert len(mappings) == 1
    assert mappings[0].label == "Test Person Mapping"


def test_external_concept(empty_graph: FIBOSemanticGraph):
    empty_graph.add_external_concept("urn:ext:SomeConcept")
    assert "urn:ext:SomeConcept" in empty_graph.external_concepts
    assert empty_graph.nx_graph.nodes["urn:ext:SomeConcept"]["node_type"] == "ExternalConcept"

    # Adding same URI again should not duplicate
    empty_graph.add_external_concept("urn:ext:SomeConcept")
    assert len(empty_graph.external_concepts) == 1


def test_serialize_deserialize(sample_graph, tmp_path):
    pkl_path = tmp_path / "test_graph.pkl"
    sample_graph.serialize(pkl_path)

    loaded = FIBOSemanticGraph.deserialize(pkl_path)
    assert len(loaded.class_concepts) == len(sample_graph.class_concepts)
    assert len(loaded.property_concepts) == len(sample_graph.property_concepts)
    assert loaded.nx_graph.number_of_nodes() == sample_graph.nx_graph.number_of_nodes()
    assert loaded.nx_graph.number_of_edges() == sample_graph.nx_graph.number_of_edges()
