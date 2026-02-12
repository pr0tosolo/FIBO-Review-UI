"""Tests for the Pydantic model exporter."""

from pathlib import Path

import pytest

from fibo_semantic_graph.models import ColumnMapping, R2RMLMapping
from fibo_semantic_graph.pydantic_export import (
    FieldSpec,
    PydanticExporter,
    _label_to_pascal,
    _label_to_snake,
    _python_type_from_xsd,
    _xsd_short,
    export_pydantic_models,
)

OWL_ZIP = (
    Path(__file__).resolve().parents[1]
    / "example-work"
    / "ontology-manager"
    / "prod.ttl.zip"
)

CARDHOLDER_SKOS = (
    "https://spec.edmcouncil.org/fibo/vocabulary/"
    "LOAN/LoansSpecific/CardAccounts/Cardholder"
)


# ── Helper tests ─────────────────────────────────────────────────────


def test_label_to_snake_basic():
    assert _label_to_snake("has date of birth") == "has_date_of_birth"


def test_label_to_snake_camelcase():
    assert _label_to_snake("hasDateOfBirth") == "has_date_of_birth"


def test_label_to_snake_hyphens():
    assert _label_to_snake("e-commerce platform") == "e_commerce_platform"


def test_label_to_snake_already_snake():
    assert _label_to_snake("already_snake_case") == "already_snake_case"


def test_label_to_pascal_basic():
    assert _label_to_pascal("person") == "Person"


def test_label_to_pascal_multi_word():
    assert _label_to_pascal("date of birth") == "DateOfBirth"


def test_label_to_pascal_hyphen():
    assert _label_to_pascal("e-commerce") == "ECommerce"


def test_xsd_type_mapping():
    assert _python_type_from_xsd("string") == "str"
    assert _python_type_from_xsd("decimal") == "float"
    assert _python_type_from_xsd("boolean") == "bool"
    assert _python_type_from_xsd("integer") == "int"
    assert _python_type_from_xsd("unknown_type") == "str"


def test_xsd_short_strips_prefix():
    assert _xsd_short("xsd:string") == "string"
    assert _xsd_short("xsd:date") == "date"
    assert _xsd_short("boolean") == "boolean"


# ── FieldSpec tests ──────────────────────────────────────────────────


def test_fieldspec_relationship():
    spec = FieldSpec(
        field_name="holds",
        python_type="CardAccount",
        is_relationship=True,
        is_optional=False,
        target_class_name="CardAccount",
    )
    assert spec.is_relationship is True
    assert spec.is_optional is False
    assert spec.target_class_name == "CardAccount"


def test_fieldspec_value():
    spec = FieldSpec(
        field_name="name",
        python_type="str",
        is_relationship=False,
        column_name="customer_name",
        column_datatype="xsd:string",
    )
    assert spec.is_relationship is False
    assert spec.column_name == "customer_name"


# ── Exporter with sample_graph ───────────────────────────────────────


def test_export_basic_structure(sample_graph):
    code = export_pydantic_models(sample_graph, ["urn:test:Person"])
    assert "from __future__ import annotations" in code
    assert "from pydantic import BaseModel, Field" in code
    assert "class Person(" in code


def test_export_includes_ancestors(sample_graph):
    code = export_pydantic_models(
        sample_graph,
        ["urn:test:Person"],
        include_ancestors=True,
    )
    assert "class LegalEntity(BaseModel):" in code
    assert "class Person(" in code


def test_export_topological_order(sample_graph):
    code = export_pydantic_models(
        sample_graph,
        ["urn:test:Person"],
        include_ancestors=True,
    )
    legal_pos = code.index("class LegalEntity")
    person_pos = code.index("class Person")
    assert legal_pos < person_pos


def test_export_inheritance(sample_graph):
    code = export_pydantic_models(
        sample_graph,
        ["urn:test:Person"],
        include_ancestors=True,
    )
    assert "class Person(LegalEntity):" in code


def test_export_relationship_field(sample_graph):
    code = export_pydantic_models(sample_graph, ["urn:test:Person"])
    assert "has_date_of_birth" in code
    assert "DateOfBirth" in code


def test_export_docstring(sample_graph):
    code = export_pydantic_models(sample_graph, ["urn:test:Person"])
    assert "an individual human being" in code


def test_export_fibo_uri(sample_graph):
    code = export_pydantic_models(sample_graph, ["urn:test:Person"])
    assert "FIBO URI:" in code
    assert "urn:test:Person" in code


def test_export_valid_python(sample_graph):
    code = export_pydantic_models(
        sample_graph,
        ["urn:test:Person", "urn:test:DateOfBirth", "urn:test:LegalEntity"],
    )
    compile(code, "<test>", "exec")


def test_export_with_r2rml(sample_graph, sample_mapping):
    sample_graph.register_mapping(sample_mapping)
    code = export_pydantic_models(sample_graph, ["urn:test:Person"])
    assert "date_of_birth" in code.lower() or "has_date_of_birth" in code


def test_export_empty_list(sample_graph):
    code = export_pydantic_models(sample_graph, [])
    assert "from __future__ import annotations" in code
    assert "class " not in code.split("Field")[-1] if "Field" in code else True


def test_export_no_ancestors(sample_graph):
    code = export_pydantic_models(
        sample_graph,
        ["urn:test:Person"],
        include_ancestors=False,
    )
    assert "class Person(BaseModel):" in code
    assert "class LegalEntity" not in code


# ── PydanticExporter instance tests ──────────────────────────────────


def test_build_field_specs(sample_graph):
    exporter = PydanticExporter(sample_graph)
    specs = exporter.build_field_specs("urn:test:Person")
    assert len(specs) >= 1
    dob_specs = [s for s in specs if "date" in s.field_name]
    assert len(dob_specs) >= 1
    assert dob_specs[0].is_relationship is True


def test_build_field_specs_with_r2rml(sample_graph, sample_mapping):
    sample_graph.register_mapping(sample_mapping)
    exporter = PydanticExporter(sample_graph)
    specs = exporter.build_field_specs("urn:test:Person")
    columns = [s for s in specs if s.column_name is not None]
    assert len(columns) >= 1


def test_get_export_order(sample_graph):
    exporter = PydanticExporter(sample_graph)
    order = exporter.get_export_order(
        ["urn:test:Person", "urn:test:LegalEntity"]
    )
    assert order.index("urn:test:LegalEntity") < order.index("urn:test:Person")


def test_export_single(sample_graph):
    exporter = PydanticExporter(sample_graph)
    code = exporter.export_single("urn:test:Person")
    assert "class Person(" in code
    compile(code, "<test>", "exec")


# ── R2RML foreign key test ───────────────────────────────────────────


def test_foreign_key_creates_relationship(sample_graph):
    fk_mapping = R2RMLMapping(
        triples_map_uri="urn:mapping:test-fk",
        label="FK Test",
        source_type="duckdb",
        subject_class_uri="urn:test:Person",
        column_mappings=[
            ColumnMapping(
                property_concept_uri="urn:test:newFK",
                column_name="entity_id",
                is_foreign_key=True,
                parent_triples_map_uri="urn:mapping:test-entity",
            ),
        ],
    )
    sample_graph.register_mapping(fk_mapping)
    exporter = PydanticExporter(sample_graph)
    specs = exporter.build_field_specs("urn:test:Person")
    fk_specs = [s for s in specs if s.column_name == "entity_id"]
    assert len(fk_specs) == 1
    assert fk_specs[0].is_relationship is True


# ── OWL enriched tests (require prod.ttl.zip) ────────────────────────


@pytest.fixture(scope="module")
def enricher():
    if not OWL_ZIP.exists():
        pytest.skip("OWL zip not found")
    from fibo_semantic_graph.owl_enricher import OWLEnricher

    return OWLEnricher(OWL_ZIP)


def test_export_with_owl(fibo_graph, enricher):
    code = export_pydantic_models(
        fibo_graph,
        [CARDHOLDER_SKOS],
        owl_enricher=enricher,
        include_ancestors=False,
    )
    assert "class Cardholder" in code
    compile(code, "<test>", "exec")


def test_owl_fields_enriched(fibo_graph, enricher):
    exporter = PydanticExporter(fibo_graph, enricher)
    specs = exporter.build_field_specs(CARDHOLDER_SKOS)
    assert len(specs) >= 2
    # Should have relationship fields from OWL restrictions
    relationships = [s for s in specs if s.is_relationship]
    assert len(relationships) >= 1


def test_owl_inherited_fields(fibo_graph, enricher):
    exporter = PydanticExporter(fibo_graph, enricher, include_inherited=True)
    specs = exporter.build_field_specs(CARDHOLDER_SKOS)
    inherited = [s for s in specs if s.inherited_from is not None]
    assert len(inherited) >= 1


def test_owl_no_inherited(fibo_graph, enricher):
    exporter = PydanticExporter(fibo_graph, enricher, include_inherited=False)
    specs = exporter.build_field_specs(CARDHOLDER_SKOS)
    inherited = [s for s in specs if s.inherited_from is not None]
    assert len(inherited) == 0


# ── FIBO integration ─────────────────────────────────────────────────


def test_fibo_multi_class_export(fibo_graph):
    uris = list(fibo_graph.class_concepts.keys())[:10]
    code = export_pydantic_models(fibo_graph, uris)
    assert "class " in code
    compile(code, "<test>", "exec")
