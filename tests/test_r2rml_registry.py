"""Tests for the R2RML mapping registry."""

from pathlib import Path

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.r2rml_registry import (
    export_r2rml_turtle,
    load_mapping_from_yaml,
    load_mappings_from_directory,
)

CONFIGS_DIR = Path(__file__).resolve().parents[1] / "configs"


def test_load_mapping_from_yaml():
    card_yaml = CONFIGS_DIR / "card_account_mapping.yaml"
    if not card_yaml.exists():
        return

    mapping = load_mapping_from_yaml(card_yaml)
    assert mapping.triples_map_uri == "urn:mapping:payment-card"
    assert mapping.source_type == "duckdb"
    assert mapping.label == "Payment Card Mapping"
    assert len(mapping.column_mappings) == 4
    assert mapping.column_mappings[0].column_name == "verification_code"


def test_load_mappings_from_directory(sample_graph):
    if not CONFIGS_DIR.exists():
        return

    count = load_mappings_from_directory(sample_graph, CONFIGS_DIR)
    assert count == 2
    assert len(sample_graph.mappings) == 2


def test_register_and_export(sample_graph, sample_mapping):
    sample_graph.register_mapping(sample_mapping)
    turtle = export_r2rml_turtle(sample_graph, "urn:mapping:test-person")

    # Check valid R2RML structure
    assert "@prefix rr:" in turtle
    assert "rr:TriplesMap" in turtle
    assert "rr:logicalTable" in turtle
    assert "rr:subjectMap" in turtle
    assert "rr:predicateObjectMap" in turtle
    assert 'rr:column "date_of_birth"' in turtle
    assert "urn:test:hasDateOfBirth" in turtle


def test_export_with_fibo_graph(fibo_graph):
    """Test R2RML export with mappings loaded from YAML into a real FIBO graph."""
    if not CONFIGS_DIR.exists():
        return

    load_mappings_from_directory(fibo_graph, CONFIGS_DIR)
    turtle = export_r2rml_turtle(fibo_graph, "urn:mapping:payment-card")

    assert "PaymentCard" in turtle
    assert "hasCardVerificationCode" in turtle
    assert "credit_cards" in turtle
