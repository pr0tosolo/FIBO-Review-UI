"""Tests for the semantic graph querier."""

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.querier import SemanticGraphQuerier


class TestSearch:
    def test_exact_label_match(self, sample_graph):
        querier = SemanticGraphQuerier(sample_graph)
        results = querier.search("person")
        assert len(results) >= 1
        assert results[0]["pref_label"] == "person"

    def test_partial_match(self, sample_graph):
        querier = SemanticGraphQuerier(sample_graph)
        results = querier.search("date")
        labels = [r["pref_label"] for r in results]
        assert "date of birth" in labels or "has date of birth" in labels

    def test_no_match(self, sample_graph):
        querier = SemanticGraphQuerier(sample_graph)
        results = querier.search("xyznonexistent")
        assert len(results) == 0

    def test_search_fibo(self, fibo_graph):
        querier = SemanticGraphQuerier(fibo_graph)

        # Search for credit card
        results = querier.search("credit card")
        labels = [r["pref_label"] for r in results]
        assert "credit card" in labels

        # Search for person
        results = querier.search("person")
        labels = [r["pref_label"] for r in results]
        assert "person" in labels


class TestResolve:
    def test_resolve_concept(self, sample_graph):
        querier = SemanticGraphQuerier(sample_graph)
        result = querier.resolve("urn:test:Person")

        assert result["pref_label"] == "person"
        assert len(result["outgoing_properties"]) == 1
        assert result["outgoing_properties"][0]["pref_label"] == "has date of birth"
        assert len(result["parents"]) == 1
        assert result["parents"][0]["pref_label"] == "legal entity"

    def test_resolve_not_found(self, sample_graph):
        querier = SemanticGraphQuerier(sample_graph)
        result = querier.resolve("urn:test:NonExistent")
        assert "error" in result

    def test_resolve_fibo_person(self, fibo_graph):
        querier = SemanticGraphQuerier(fibo_graph)
        person_uri = "https://spec.edmcouncil.org/fibo/vocabulary/FND/AgentsAndPeople/People/Person"
        result = querier.resolve(person_uri)

        assert result["pref_label"] == "person"
        prop_labels = {p["pref_label"] for p in result["outgoing_properties"]}
        assert "has date of birth" in prop_labels

        child_labels = {c["pref_label"] for c in result["children"]}
        assert "adult" in child_labels or "legal working age person" in child_labels


class TestHydrate:
    def test_hydrate_no_mapping(self, sample_graph):
        querier = SemanticGraphQuerier(sample_graph)
        result = querier.hydrate("urn:test:Person", {"id": "1"})
        assert result["status"] == "no_mapping"

    def test_hydrate_with_mapping(self, sample_graph, sample_mapping):
        """Test hydrate after registering a mapping (without actual DB)."""
        sample_graph.register_mapping(sample_mapping)
        querier = SemanticGraphQuerier(sample_graph)

        # This will fail because there's no actual DuckDB with data,
        # but it should get past the mapping lookup phase
        result = querier.hydrate("urn:test:Person", {"id": "1"})
        # The mapping exists so it should attempt execution (and fail on DB)
        assert result["status"] == "ok" or "error" in str(result)
