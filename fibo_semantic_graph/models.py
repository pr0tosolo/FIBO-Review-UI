"""Data models for the FIBO Semantic Graph.

Defines the core dataclasses that represent nodes (ClassConcepts),
typed edges (PropertyConcepts), and R2RML mappings to physical data.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ClassConceptNode:
    """A FIBO ClassConcept -- an entity type in the ontology graph.

    ClassConcepts represent things: contracts, parties, instruments,
    accounts, etc. They are the nodes of the semantic graph.
    """

    uri: str
    """Full URI, e.g. ``https://spec.edmcouncil.org/fibo/vocabulary/FND/AgentsAndPeople/People/Person``."""

    pref_label: str
    """Preferred human-readable label from ``skos:prefLabel``."""

    definition: str
    """Formal definition from ``skos:definition``."""

    fibo_module: str
    """Module path extracted from URI, e.g. ``FND/AgentsAndPeople/People``."""

    broader_uris: list[str] = field(default_factory=list)
    """Parent concept URIs from ``skos:broader``."""

    is_defined_by: str | None = None
    """Link to the OWL ontology definition via ``rdfs:isDefinedBy``."""

    explanatory_note: str | None = None
    """Extended explanation from ``cmns-av:explanatoryNote``."""

    abbreviation: str | None = None
    """Short form from ``cmns-av:abbreviation``."""

    adapted_from: str | None = None
    """Source reference from ``cmns-av:adaptedFrom``."""

    example: str | None = None
    """Usage example from ``skos:example``."""


@dataclass
class PropertyConceptEdge:
    """A FIBO PropertyConcept -- a typed relationship between ClassConcepts.

    PropertyConcepts represent properties/relationships. When both
    ``domain_uri`` and ``range_uri`` are present, they form a directed
    typed edge in the graph:

        {domain ClassConcept} --[pref_label]--> {range ClassConcept}

    Example: Person --[has date of birth]--> DateOfBirth
    """

    uri: str
    """Full URI of the property concept."""

    pref_label: str
    """Preferred label, e.g. ``has date of birth``."""

    definition: str
    """Formal definition from ``skos:definition``."""

    fibo_module: str
    """Module path extracted from URI."""

    domain_uri: str | None = None
    """FROM node -- the ClassConcept this property belongs to (``fibo-skos:domainRelated``)."""

    range_uri: str | None = None
    """TO node -- the ClassConcept this property points to (``fibo-skos:rangeRelated``)."""

    broader_uris: list[str] = field(default_factory=list)
    """Parent property URIs from ``skos:broader``."""

    is_defined_by: str | None = None
    """Link to the OWL ontology definition via ``rdfs:isDefinedBy``."""

    explanatory_note: str | None = None
    """Extended explanation from ``cmns-av:explanatoryNote``."""

    @property
    def has_complete_edge(self) -> bool:
        """True if both domain and range are specified (can form a graph edge)."""
        return self.domain_uri is not None and self.range_uri is not None


@dataclass
class ColumnMapping:
    """Maps a physical database column to a FIBO PropertyConcept.

    This is the leaf of the R2RML mapping chain: it says
    "this column in the SQL result provides the value for this property".
    """

    property_concept_uri: str
    """The PropertyConcept URI this column provides data for."""

    column_name: str
    """Physical column name in the SQL result set."""

    datatype: str | None = None
    """XSD datatype, e.g. ``xsd:string``, ``xsd:date``, ``xsd:decimal``."""

    is_foreign_key: bool = False
    """True if this column is a foreign key to another TriplesMap."""

    parent_triples_map_uri: str | None = None
    """For foreign keys: the TriplesMap that resolves the referenced entity."""

    join_column: str | None = None
    """For foreign keys: the join column in the parent table."""


@dataclass
class R2RMLMapping:
    """An R2RML TriplesMap linking a FIBO ClassConcept to physical data.

    Following the W3C R2RML standard, a TriplesMap specifies:
    - A LogicalTable (SQL query or table reference)
    - A SubjectMap (which ClassConcept the rows represent)
    - PredicateObjectMaps (which columns map to which PropertyConcepts)

    This enables the resolution chain:
        ClassConcept -> TriplesMap -> SQL Query -> Physical Data
    """

    triples_map_uri: str
    """Unique identifier for this mapping."""

    label: str
    """Human-readable name for this mapping."""

    source_type: str
    """Data source type: ``duckdb``, ``postgresql``, ``snowflake``, ``api``."""

    subject_class_uri: str
    """The ClassConcept URI that this mapping resolves."""

    sql_query: str | None = None
    """SQL query to execute (with ``:param`` placeholders)."""

    connection_string: str | None = None
    """Database connection string."""

    endpoint_url: str | None = None
    """For API sources: the HTTP endpoint URL."""

    column_mappings: list[ColumnMapping] = field(default_factory=list)
    """Maps each column in the SQL result to a PropertyConcept."""

    subject_template: str | None = None
    """IRI template for generated subjects, e.g. ``urn:fibo:{id}``."""

    sla_ms: int | None = None
    """Expected query latency in milliseconds."""

    latency_class: str | None = None
    """Latency tier: ``hot`` (<300ms), ``warm`` (300-1000ms), ``cold`` (>1000ms)."""
