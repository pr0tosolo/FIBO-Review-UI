"""Semantic graph query and resolution engine.

Implements the customer flow:
    Search -> Resolve -> Hydrate

1. Search: Find ClassConcepts by name or description
2. Resolve: Get all properties, hierarchy, and R2RML mappings for a concept
3. Hydrate: Execute the SQL mapping and return physical data with semantic labels
"""

from __future__ import annotations

import logging
import re
from typing import Any

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.models import R2RMLMapping

logger = logging.getLogger(__name__)


class SemanticGraphQuerier:
    """Query engine for the FIBO Semantic Graph."""

    def __init__(self, graph: FIBOSemanticGraph) -> None:
        self.graph = graph
        self._label_index: dict[str, str] | None = None

    def _ensure_index(self) -> None:
        """Build the search index on first use."""
        if self._label_index is not None:
            return

        self._label_index = {}
        for uri, node in self.graph.class_concepts.items():
            if node.pref_label:
                self._label_index[node.pref_label.lower()] = uri
        for uri, prop in self.graph.property_concepts.items():
            if prop.pref_label:
                self._label_index[prop.pref_label.lower()] = uri

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search for concepts matching a query string.

        Matches against pref_label and definition using substring search.
        Results are sorted by relevance (exact label match > label contains > definition contains).
        """
        self._ensure_index()
        query_lower = query.lower()
        results: list[tuple[int, dict[str, Any]]] = []

        # Search ClassConcepts
        for uri, node in self.graph.class_concepts.items():
            score = self._score_match(query_lower, node.pref_label, node.definition)
            if score > 0:
                results.append((
                    score,
                    {
                        "uri": uri,
                        "pref_label": node.pref_label,
                        "definition": node.definition[:200],
                        "type": "ClassConcept",
                        "module": node.fibo_module,
                    },
                ))

        # Search PropertyConcepts
        for uri, prop in self.graph.property_concepts.items():
            score = self._score_match(query_lower, prop.pref_label, prop.definition)
            if score > 0:
                results.append((
                    score,
                    {
                        "uri": uri,
                        "pref_label": prop.pref_label,
                        "definition": prop.definition[:200],
                        "type": "PropertyConcept",
                        "module": prop.fibo_module,
                        "domain": prop.domain_uri,
                        "range": prop.range_uri,
                    },
                ))

        # Sort by score descending, then by label
        results.sort(key=lambda x: (-x[0], x[1].get("pref_label", "")))
        return [r[1] for r in results[:limit]]

    @staticmethod
    def _score_match(query: str, label: str, definition: str) -> int:
        """Score a concept's relevance to the query. 0 = no match."""
        label_lower = label.lower() if label else ""
        def_lower = definition.lower() if definition else ""

        if label_lower == query:
            return 100  # Exact label match
        if label_lower.startswith(query):
            return 80  # Label starts with query
        if query in label_lower:
            return 60  # Query found in label
        # Check individual words
        query_words = query.split()
        if all(w in label_lower for w in query_words):
            return 50  # All query words in label
        if query in def_lower:
            return 30  # Query found in definition
        if all(w in def_lower for w in query_words):
            return 20  # All query words in definition
        return 0

    def resolve(self, class_uri: str) -> dict[str, Any]:
        """Resolve a ClassConcept: get its properties, hierarchy, and mappings.

        This is the core resolution that shows how a concept connects to
        other concepts and to physical data.
        """
        G = self.graph.nx_graph

        if class_uri not in G:
            return {"error": f"Concept not found: {class_uri}"}

        node_data = dict(G.nodes[class_uri])
        concept = self.graph.class_concepts.get(class_uri)

        # Outgoing property edges: {domain} -[property]-> {range}
        outgoing = self.graph.get_properties_of(class_uri)

        # Incoming property edges: {source} -[property]-> {this concept}
        incoming = self.graph.get_incoming_properties(class_uri)

        # Hierarchy
        hierarchy = self.graph.get_hierarchy(class_uri)
        parents_info = []
        for p_uri in hierarchy["parents"]:
            p_label = G.nodes.get(p_uri, {}).get("pref_label", p_uri.rsplit("/", 1)[-1])
            parents_info.append({"uri": p_uri, "pref_label": p_label})

        children_info = []
        for c_uri in hierarchy["children"]:
            c_label = G.nodes.get(c_uri, {}).get("pref_label", c_uri.rsplit("/", 1)[-1])
            children_info.append({"uri": c_uri, "pref_label": c_label})

        # R2RML mappings
        mappings = self.graph.get_mappings_for(class_uri)
        mapping_info = []
        for m in mappings:
            mapping_info.append({
                "triples_map_uri": m.triples_map_uri,
                "label": m.label,
                "source_type": m.source_type,
                "sql_query": m.sql_query,
                "columns": [
                    {
                        "column": cm.column_name,
                        "property": cm.property_concept_uri.rsplit("/", 1)[-1],
                        "datatype": cm.datatype,
                    }
                    for cm in m.column_mappings
                ],
            })

        return {
            "uri": class_uri,
            "pref_label": node_data.get("pref_label", ""),
            "definition": concept.definition if concept else "",
            "module": node_data.get("fibo_module", ""),
            "outgoing_properties": outgoing,
            "incoming_properties": incoming,
            "parents": parents_info,
            "children": children_info,
            "r2rml_mappings": mapping_info,
        }

    def hydrate(
        self,
        class_uri: str,
        params: dict[str, Any],
        connection_override: str | None = None,
    ) -> dict[str, Any]:
        """Execute an R2RML mapping and return physical data with semantic labels.

        Parameters
        ----------
        class_uri:
            The ClassConcept URI to hydrate.
        params:
            Query parameters (e.g. ``{"id": "CC001"}``).
        connection_override:
            Override the connection string from the mapping.
            Useful for pointing to a local DuckDB file.
        """
        mappings = self.graph.get_mappings_for(class_uri)
        if not mappings:
            return {
                "status": "no_mapping",
                "concept": class_uri,
                "message": "No R2RML mapping registered for this concept",
            }

        all_results = {}
        for mapping in mappings:
            try:
                rows = self._execute_mapping(mapping, params, connection_override)
                # Map columns back to semantic labels
                semantic_rows = []
                for row in rows:
                    semantic_row = {}
                    for cm in mapping.column_mappings:
                        col = cm.column_name
                        if col in row:
                            # Look up the PropertyConcept label
                            prop = self.graph.property_concepts.get(cm.property_concept_uri)
                            label = prop.pref_label if prop else col
                            semantic_row[label] = row[col]
                    # Also include unmapped columns with their raw names
                    for col, val in row.items():
                        mapped_cols = {cm.column_name for cm in mapping.column_mappings}
                        if col not in mapped_cols:
                            semantic_row[col] = val
                    semantic_rows.append(semantic_row)

                all_results[mapping.triples_map_uri] = {
                    "label": mapping.label,
                    "source_type": mapping.source_type,
                    "rows": semantic_rows,
                }
            except Exception as exc:
                logger.error("Hydration failed for %s: %s", mapping.triples_map_uri, exc)
                all_results[mapping.triples_map_uri] = {
                    "label": mapping.label,
                    "error": str(exc),
                }

        concept = self.graph.class_concepts.get(class_uri)
        return {
            "status": "ok",
            "concept": class_uri,
            "pref_label": concept.pref_label if concept else "",
            "data": all_results,
        }

    def _execute_mapping(
        self,
        mapping: R2RMLMapping,
        params: dict[str, Any],
        connection_override: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a single R2RML mapping against its data source."""
        if mapping.source_type == "duckdb":
            return self._execute_duckdb(mapping, params, connection_override)
        elif mapping.source_type in ("postgresql", "mysql"):
            return self._execute_sqlalchemy(mapping, params, connection_override)
        else:
            raise NotImplementedError(
                f"Source type '{mapping.source_type}' not yet implemented. "
                f"Supported: duckdb, postgresql, mysql"
            )

    @staticmethod
    def _execute_duckdb(
        mapping: R2RMLMapping,
        params: dict[str, Any],
        connection_override: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a DuckDB query from an R2RML mapping."""
        import duckdb

        conn_str = connection_override or mapping.connection_string or ":memory:"
        sql = mapping.sql_query
        if not sql:
            raise ValueError(f"No SQL query in mapping {mapping.triples_map_uri}")

        # Replace :param placeholders with $param for DuckDB
        param_values = []
        param_names = re.findall(r":(\w+)", sql)
        for name in param_names:
            if name not in params:
                raise ValueError(f"Missing parameter: {name}")
            sql = sql.replace(f":{name}", "?", 1)
            param_values.append(params[name])

        con = duckdb.connect(conn_str, read_only=True)
        try:
            result = con.execute(sql, param_values)
            columns = [desc[0] for desc in result.description]
            rows = []
            for row_tuple in result.fetchall():
                rows.append(dict(zip(columns, row_tuple)))
            return rows
        finally:
            con.close()

    @staticmethod
    def _execute_sqlalchemy(
        mapping: R2RMLMapping,
        params: dict[str, Any],
        connection_override: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a SQL query via SQLAlchemy (PostgreSQL, MySQL, etc.)."""
        from sqlalchemy import create_engine, text

        conn_str = connection_override or mapping.connection_string
        if not conn_str:
            raise ValueError(f"No connection string in mapping {mapping.triples_map_uri}")

        engine = create_engine(conn_str)
        sql = mapping.sql_query
        if not sql:
            raise ValueError(f"No SQL query in mapping {mapping.triples_map_uri}")

        with engine.connect() as conn:
            result = conn.execute(text(sql), params)
            columns = list(result.keys())
            rows = []
            for row_tuple in result.fetchall():
                rows.append(dict(zip(columns, row_tuple)))
            return rows
