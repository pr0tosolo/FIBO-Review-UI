#!/usr/bin/env python3
"""Build and validate a FIBO Semantic Graph from the SKOS vocabulary.

Usage:
    python scripts/build_graph.py \\
        --input ../fiboOntology/fibo-vP.ttl \\
        --modules FND LOAN \\
        --output graph.pkl \\
        --validate
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Add the parent directory to the path so we can import the package
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fibo_semantic_graph.skos_parser import FIBOSKOSParser


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a FIBO Semantic Graph from the SKOS vocabulary"
    )
    parser.add_argument(
        "--input",
        type=str,
        required=True,
        help="Path to fibo-vP.ttl",
    )
    parser.add_argument(
        "--modules",
        nargs="*",
        default=None,
        help="FIBO modules to include (e.g. FND LOAN). Omit for all.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="graph.pkl",
        help="Output pickle file path (default: graph.pkl)",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Print validation statistics after building",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        sys.exit(1)

    # Parse and build
    skos_parser = FIBOSKOSParser()
    graph = skos_parser.load(input_path, modules=args.modules)

    # Validate
    if args.validate:
        print()
        print(graph.summary())
        print()

        # Show some example property edges
        stats = graph.validate()
        if stats["property_edges"] > 0:
            print("Example property edges (domain -[property]-> range):")
            print("-" * 60)
            shown = 0
            for u, v, key, data in graph.nx_graph.edges(keys=True, data=True):
                if data.get("edge_type") == "property" and shown < 10:
                    u_label = graph.nx_graph.nodes[u].get("pref_label", u)
                    v_label = graph.nx_graph.nodes[v].get("pref_label", v)
                    p_label = data.get("pref_label", key)
                    print(f"  {u_label} --[{p_label}]--> {v_label}")
                    shown += 1
            print()

    # Serialize
    output_path = Path(args.output)
    graph.serialize(output_path)
    print(f"Graph saved to {output_path}")


if __name__ == "__main__":
    main()
