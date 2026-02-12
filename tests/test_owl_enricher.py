"""Tests for the OWL restriction enricher."""

from pathlib import Path

import pytest

from fibo_semantic_graph.owl_enricher import (
    OWLEnricher,
    OWLRestriction,
    _normalize_fibo_path,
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

PERSON_SKOS = (
    "https://spec.edmcouncil.org/fibo/vocabulary/"
    "FND/AgentsAndPeople/People/Person"
)


# ── URI normalization tests ──────────────────────────────────────────


def test_normalize_skos_uri():
    uri = "https://spec.edmcouncil.org/fibo/vocabulary/LOAN/LoansSpecific/CardAccounts/Cardholder"
    assert _normalize_fibo_path(uri) == "LOAN/LoansSpecific/CardAccounts/Cardholder"


def test_normalize_owl_uri_with_version():
    uri = "https://spec.edmcouncil.org/fibo/ontology/master/2025Q4/LOAN/LoansSpecific/CardAccounts/Cardholder"
    assert _normalize_fibo_path(uri) == "LOAN/LoansSpecific/CardAccounts/Cardholder"


def test_normalize_owl_uri_no_version():
    uri = "https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/Cardholder"
    assert _normalize_fibo_path(uri) == "LOAN/LoansSpecific/CardAccounts/Cardholder"


# ── OWL enricher tests (require prod.ttl.zip) ────────────────────────


@pytest.fixture(scope="module")
def enricher():
    if not OWL_ZIP.exists():
        pytest.skip(f"OWL zip not found at {OWL_ZIP}")
    return OWLEnricher(OWL_ZIP)


def test_enricher_loads(enricher):
    assert enricher.class_count > 2000


def test_cardholder_direct_restrictions(enricher):
    direct = enricher.get_direct_restrictions(CARDHOLDER_SKOS)
    assert len(direct) >= 2
    assert all(not r.inherited for r in direct)

    # Should have a "holds" restriction targeting CardAccount
    holds = [r for r in direct if "hold" in r.property_label]
    assert len(holds) >= 1
    assert any(r.target_label == "CardAccount" for r in holds)


def test_cardholder_all_restrictions(enricher):
    all_restrictions = enricher.get_restrictions(CARDHOLDER_SKOS)
    assert len(all_restrictions) >= 6  # direct + inherited

    # Should have both direct and inherited
    direct = [r for r in all_restrictions if not r.inherited]
    inherited = [r for r in all_restrictions if r.inherited]
    assert len(direct) >= 2
    assert len(inherited) >= 2


def test_cardholder_parent_chain(enricher):
    chain = enricher.get_parent_chain(CARDHOLDER_SKOS)
    assert len(chain) >= 3  # Cardholder, CustomerAccountHolder, AccountHolder, ...

    # First should be Cardholder itself
    assert chain[0]["class_name"] == "Cardholder"
    # Should include CustomerAccountHolder
    names = [c["class_name"] for c in chain]
    assert "CustomerAccountHolder" in names


def test_cardholder_inherited_owner_restrictions(enricher):
    all_restrictions = enricher.get_restrictions(CARDHOLDER_SKOS)
    owner_restrictions = [r for r in all_restrictions if r.source_class_label == "Owner"]
    assert len(owner_restrictions) >= 1
    owner_labels = [r.property_label for r in owner_restrictions]
    assert any("own" in label for label in owner_labels)


def test_unknown_concept_returns_empty(enricher):
    assert enricher.get_restrictions("https://example.com/nonexistent") == []
    assert enricher.get_parent_chain("https://example.com/nonexistent") == []


def test_person_restrictions(enricher):
    restrictions = enricher.get_restrictions(PERSON_SKOS)
    # Person should have some restrictions
    assert len(restrictions) >= 1


def test_restriction_dataclass_fields():
    r = OWLRestriction(
        property_uri="urn:test:holds",
        property_label="holds",
        restriction_kind="some",
        target_uri="urn:test:Account",
        target_label="Account",
        source_class="urn:test:Holder",
        source_class_label="Holder",
    )
    assert r.property_label == "holds"
    assert r.inherited is False
    assert r.is_required is False
    assert r.cardinality is None
