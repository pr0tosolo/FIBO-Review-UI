#!/usr/bin/env python3
"""Interactive demo of the FIBO Semantic Graph query engine.

Shows the full customer flow: Search -> Resolve -> Hydrate.

Usage:
    python scripts/demo_query.py --ttl ../fiboOntology/fibo-vP.ttl --modules FND LOAN

Interactive commands:
    search <query>              - Find concepts matching a query
    resolve <uri_or_label>      - Show properties, hierarchy, and mappings
    hydrate <uri> --key value   - Execute R2RML mapping with parameters
    export <triples_map_uri>    - Export mapping as R2RML Turtle
    summary                     - Show graph statistics
    quit                        - Exit
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fibo_semantic_graph.skos_parser import FIBOSKOSParser
from fibo_semantic_graph.r2rml_registry import (
    export_r2rml_turtle,
    load_mappings_from_directory,
    mapping_summary,
)
from fibo_semantic_graph.querier import SemanticGraphQuerier


def main() -> None:
    parser = argparse.ArgumentParser(description="FIBO Semantic Graph Demo")
    parser.add_argument("--ttl", type=str, required=True, help="Path to fibo-vP.ttl")
    parser.add_argument("--modules", nargs="*", default=None, help="FIBO modules to load")
    parser.add_argument("--mappings", type=str, default=None, help="Directory with YAML mapping configs")
    parser.add_argument("--graph", type=str, default=None, help="Load from pickle instead of parsing TTL")
    parser.add_argument("--verbose", action="store_true")

    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)-8s %(name)s: %(message)s",
    )

    # Load graph
    if args.graph:
        from fibo_semantic_graph.graph import FIBOSemanticGraph
        graph = FIBOSemanticGraph.deserialize(args.graph)
    else:
        skos_parser = FIBOSKOSParser()
        graph = skos_parser.load(args.ttl, modules=args.modules)

    # Load mappings if directory provided
    if args.mappings:
        count = load_mappings_from_directory(graph, args.mappings)
        print(f"Loaded {count} R2RML mappings from {args.mappings}")
    else:
        # Try default configs directory
        default_configs = Path(__file__).resolve().parents[1] / "configs"
        if default_configs.exists():
            count = load_mappings_from_directory(graph, default_configs)
            if count:
                print(f"Loaded {count} R2RML mappings from {default_configs}")

    querier = SemanticGraphQuerier(graph)

    print()
    print(graph.summary())
    print()
    print("Commands: search <query> | resolve <uri_or_label> | hydrate <uri> --key val | export <uri> | summary | quit")
    print()

    while True:
        try:
            line = input("fibo> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not line:
            continue

        parts = line.split(maxsplit=1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""

        if cmd == "quit" or cmd == "exit":
            break
        elif cmd == "summary":
            print(graph.summary())
        elif cmd == "search":
            _do_search(querier, rest)
        elif cmd == "resolve":
            _do_resolve(querier, graph, rest)
        elif cmd == "hydrate":
            _do_hydrate(querier, graph, rest)
        elif cmd == "export":
            _do_export(graph, rest)
        elif cmd == "mappings":
            _do_list_mappings(graph)
        else:
            print(f"Unknown command: {cmd}")

        print()


def _do_search(querier: SemanticGraphQuerier, query: str) -> None:
    if not query:
        print("Usage: search <query>")
        return

    results = querier.search(query)
    if not results:
        print(f"No results for '{query}'")
        return

    print(f"Found {len(results)} results for '{query}':")
    for r in results:
        type_tag = "C" if r["type"] == "ClassConcept" else "P"
        print(f"  [{type_tag}] {r['pref_label']}")
        print(f"      {r['definition'][:120]}")
        print(f"      URI: {r['uri']}")
        if r["type"] == "PropertyConcept":
            domain = r.get("domain", "")
            range_ = r.get("range", "")
            if domain:
                domain = domain.rsplit("/", 1)[-1]
            if range_:
                range_ = range_.rsplit("/", 1)[-1]
            if domain or range_:
                print(f"      Edge: {domain or '?'} --> {range_ or '?'}")


def _do_resolve(querier: SemanticGraphQuerier, graph, query: str) -> None:
    if not query:
        print("Usage: resolve <uri_or_label>")
        return

    # If it's a label, search for it first
    uri = query
    if not query.startswith("http"):
        results = querier.search(query, limit=1)
        if not results:
            print(f"No concept found for '{query}'")
            return
        uri = results[0]["uri"]
        print(f"Resolved '{query}' -> {results[0]['pref_label']}")

    resolution = querier.resolve(uri)
    if "error" in resolution:
        print(resolution["error"])
        return

    print(f"\n{resolution['pref_label']} ({resolution['module']})")
    print(f"  {resolution['definition'][:200]}")

    if resolution["parents"]:
        print(f"\n  Parents (broader):")
        for p in resolution["parents"]:
            print(f"    ^ {p['pref_label']}")

    if resolution["children"]:
        print(f"\n  Children (narrower):")
        for c in resolution["children"]:
            print(f"    v {c['pref_label']}")

    if resolution["outgoing_properties"]:
        print(f"\n  Outgoing properties ({resolution['pref_label']} --[prop]--> target):")
        for prop in resolution["outgoing_properties"]:
            print(f"    --[{prop['pref_label']}]--> {prop['target_label']}")

    if resolution["incoming_properties"]:
        print(f"\n  Incoming properties (source --[prop]--> {resolution['pref_label']}):")
        for prop in resolution["incoming_properties"]:
            print(f"    {prop['source_label']} --[{prop['pref_label']}]-->")

    if resolution["r2rml_mappings"]:
        print(f"\n  R2RML Mappings:")
        for m in resolution["r2rml_mappings"]:
            print(f"    {m['label']} [{m['source_type']}]")
            if m.get("sql_query"):
                print(f"      SQL: {m['sql_query'][:100]}")
            for col in m.get("columns", []):
                print(f"      {col['column']} -> {col['property']} ({col['datatype'] or 'string'})")
    else:
        print(f"\n  No R2RML mappings registered.")


def _do_hydrate(querier: SemanticGraphQuerier, graph, rest: str) -> None:
    # Parse: hydrate <uri_or_label> --key value --key2 value2
    parts = rest.split()
    if not parts:
        print("Usage: hydrate <uri_or_label> --key value [--key2 value2 ...]")
        return

    query = parts[0]
    params = {}
    i = 1
    while i < len(parts) - 1:
        if parts[i].startswith("--"):
            key = parts[i][2:]
            params[key] = parts[i + 1]
            i += 2
        else:
            i += 1

    # Resolve label to URI if needed
    uri = query
    if not query.startswith("http"):
        results = querier.search(query, limit=1)
        if not results:
            print(f"No concept found for '{query}'")
            return
        uri = results[0]["uri"]

    result = querier.hydrate(uri, params)
    print(json.dumps(result, indent=2, default=str))


def _do_export(graph, rest: str) -> None:
    if not rest:
        print("Usage: export <triples_map_uri>")
        if graph.mappings:
            print("Available mappings:")
            for uri in graph.mappings:
                print(f"  {uri}")
        return

    try:
        turtle = export_r2rml_turtle(graph, rest.strip())
        print(turtle)
    except ValueError as e:
        print(str(e))


def _do_list_mappings(graph) -> None:
    if not graph.mappings:
        print("No mappings registered.")
        return
    for uri, m in graph.mappings.items():
        print(mapping_summary(m))
        print()


if __name__ == "__main__":
    main()
