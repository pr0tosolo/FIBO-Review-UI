"""Tests for the FIBO SKOS parser against the real TTL file."""

import pytest

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.skos_parser import FIBOSKOSParser


class TestSKOSParser:
    def test_parse_fnd_loan(self, fibo_graph: FIBOSemanticGraph):
        stats = fibo_graph.validate()

        # Should have hundreds of concepts
        assert stats["class_concepts"] > 400
        assert stats["property_concepts"] > 200

        # Should have hierarchy edges
        assert stats["hierarchy_edges"] > 300

        # Should have typed property edges
        assert stats["property_edges"] > 50

    def test_person_concept_exists(self, fibo_graph: FIBOSemanticGraph):
        person_uri = "https://spec.edmcouncil.org/fibo/vocabulary/FND/AgentsAndPeople/People/Person"
        assert person_uri in fibo_graph.class_concepts

        person = fibo_graph.class_concepts[person_uri]
        assert person.pref_label == "person"
        assert "individual" in person.definition.lower() or "human" in person.definition.lower()
        assert person.fibo_module == "FND/AgentsAndPeople/People"

    def test_has_date_of_birth_property(self, fibo_graph: FIBOSemanticGraph):
        prop_uri = "https://spec.edmcouncil.org/fibo/vocabulary/FND/AgentsAndPeople/People/hasDateOfBirth"
        assert prop_uri in fibo_graph.property_concepts

        prop = fibo_graph.property_concepts[prop_uri]
        assert prop.pref_label == "has date of birth"
        assert prop.domain_uri is not None
        assert "Person" in prop.domain_uri
        assert prop.range_uri is not None
        assert "DateOfBirth" in prop.range_uri
        assert prop.has_complete_edge

    def test_payment_card_concept(self, fibo_graph: FIBOSemanticGraph):
        card_uri = "https://spec.edmcouncil.org/fibo/vocabulary/LOAN/LoansSpecific/CardAccounts/PaymentCard"
        assert card_uri in fibo_graph.class_concepts

        # PaymentCard should have outgoing property edges
        props = fibo_graph.get_properties_of(card_uri)
        prop_labels = {p["pref_label"] for p in props}
        assert "has card verification code" in prop_labels

    def test_module_filter(self):
        """Module filtering should exclude concepts from other modules."""
        assert FIBOSKOSParser._in_modules(
            "https://spec.edmcouncil.org/fibo/vocabulary/FND/Agreements/Contracts/Contract",
            ["FND"],
        )
        assert not FIBOSKOSParser._in_modules(
            "https://spec.edmcouncil.org/fibo/vocabulary/SEC/Securities/Bonds/Bond",
            ["FND", "LOAN"],
        )

    def test_extract_module(self):
        assert FIBOSKOSParser._extract_module(
            "https://spec.edmcouncil.org/fibo/vocabulary/FND/AgentsAndPeople/People/Person"
        ) == "FND/AgentsAndPeople/People"
        assert FIBOSKOSParser._extract_module(
            "https://spec.edmcouncil.org/fibo/vocabulary/LOAN/LoansSpecific/CardAccounts/CreditCard"
        ) == "LOAN/LoansSpecific/CardAccounts"
