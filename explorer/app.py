"""FIBO Semantic Graph Explorer -- Streamlit UI.

Interactive search, force-directed graph visualization, and concept
resolution for the FIBO Semantic Graph.

Usage::

    cd Semantic-graph
    streamlit run explorer/app.py
"""

import sys
from collections import deque
from pathlib import Path

import streamlit as st
from streamlit_agraph import Config, Edge, Node, agraph

# Ensure the package is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fibo_semantic_graph.graph import FIBOSemanticGraph
from fibo_semantic_graph.owl_enricher import OWLEnricher
from fibo_semantic_graph.querier import SemanticGraphQuerier
from fibo_semantic_graph.r2rml_registry import load_mappings_from_directory
from fibo_semantic_graph.skos_parser import FIBOSKOSParser
from fibo_semantic_graph.pydantic_export import export_pydantic_models
from fibo_semantic_graph.tigergraph import export_gsql_schema

# ── Paths ─────────────────────────────────────────────────────────────

FIBO_TTL = Path(__file__).resolve().parents[2] / "fiboOntology" / "fibo-vP.ttl"
CONFIGS_DIR = Path(__file__).resolve().parents[1] / "configs"
OWL_ZIP = (
    Path(__file__).resolve().parents[1]
    / "example-work"
    / "ontology-manager"
    / "prod.ttl.zip"
)

# ── Colors ────────────────────────────────────────────────────────────

COLOR_SELECTED = "#F39C12"  # Gold
COLOR_CLASS = "#3498DB"  # Blue
COLOR_EXTERNAL = "#95A5A6"  # Gray
COLOR_PROPERTY_EDGE = "#27AE60"  # Green
COLOR_HIERARCHY_EDGE = "#9B59B6"  # Purple

# ── Page config ───────────────────────────────────────────────────────

st.set_page_config(
    layout="wide",
    page_title="FIBO Graph Explorer",
    page_icon="🔗",
)

# ── Session state defaults ────────────────────────────────────────────

if "selected_uri" not in st.session_state:
    st.session_state["selected_uri"] = None


# ── Data loading (cached) ────────────────────────────────────────────


@st.cache_resource
def load_graph(modules: tuple[str, ...] | None) -> tuple[FIBOSemanticGraph, SemanticGraphQuerier]:
    """Parse FIBO TTL and build the semantic graph + querier."""
    parser = FIBOSKOSParser()
    mod_list = list(modules) if modules else None
    graph = parser.load(str(FIBO_TTL), modules=mod_list)

    if CONFIGS_DIR.exists():
        load_mappings_from_directory(graph, CONFIGS_DIR)

    querier = SemanticGraphQuerier(graph)
    return graph, querier


@st.cache_resource
def load_owl_enricher() -> OWLEnricher | None:
    """Load the OWL enricher from prod.ttl.zip (returns None if unavailable)."""
    if not OWL_ZIP.exists():
        return None
    return OWLEnricher(OWL_ZIP)


# ── Subgraph builder ─────────────────────────────────────────────────


def build_subgraph(
    graph: FIBOSemanticGraph,
    center_uri: str,
    depth: int = 1,
    max_nodes: int = 150,
) -> tuple[list[Node], list[Edge]]:
    """BFS from center_uri to collect nearby nodes and edges for visualization."""
    G = graph.nx_graph
    if center_uri not in G:
        return [], []

    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(center_uri, 0)])
    collected_edges: list[tuple[str, str, dict]] = []

    while queue:
        uri, d = queue.popleft()
        if uri in visited:
            continue
        visited.add(uri)
        if len(visited) >= max_nodes:
            break

        if d < depth:
            # Outgoing edges
            for _, target, data in G.out_edges(uri, data=True):
                etype = data.get("edge_type", "")
                if etype in ("property", "broader"):
                    collected_edges.append((uri, target, data))
                    if target not in visited:
                        queue.append((target, d + 1))

            # Incoming edges
            for source, _, data in G.in_edges(uri, data=True):
                etype = data.get("edge_type", "")
                if etype in ("property", "broader"):
                    collected_edges.append((source, uri, data))
                    if source not in visited:
                        queue.append((source, d + 1))

    # Build agraph nodes
    nodes: list[Node] = []
    for uri in visited:
        node_data = G.nodes.get(uri, {})
        ntype = node_data.get("node_type", "")
        label = node_data.get("pref_label", uri.rsplit("/", 1)[-1])
        # Truncate long labels
        if len(label) > 30:
            label = label[:28] + ".."

        if uri == center_uri:
            color = COLOR_SELECTED
            size = 35
        elif ntype == "ExternalConcept":
            color = COLOR_EXTERNAL
            size = 20
        else:
            color = COLOR_CLASS
            size = 25

        definition = node_data.get("definition", "")
        module = node_data.get("fibo_module", "")
        tooltip = f"{label}\n{module}\n{definition[:120]}" if definition else label

        nodes.append(Node(id=uri, label=label, size=size, color=color, title=tooltip))

    # Build agraph edges
    edges: list[Edge] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for src, tgt, data in collected_edges:
        if src not in visited or tgt not in visited:
            continue
        etype = data.get("edge_type", "")
        elabel = data.get("pref_label", "broader" if etype == "broader" else "")
        edge_key = (src, tgt, elabel)
        if edge_key in seen_edges:
            continue
        seen_edges.add(edge_key)

        color = COLOR_HIERARCHY_EDGE if etype == "broader" else COLOR_PROPERTY_EDGE
        edges.append(
            Edge(source=src, target=tgt, label=elabel, color=color, type="CURVE_SMOOTH")
        )

    return nodes, edges


# ── Sidebar ───────────────────────────────────────────────────────────

st.sidebar.title("FIBO Graph Explorer")

if not FIBO_TTL.exists():
    st.error(f"FIBO TTL not found at `{FIBO_TTL}`")
    st.stop()

# Module filter
ALL_MODULES = ("BE", "CAE", "DER", "FBC", "FND", "IND", "LOAN", "SEC")
selected_modules = st.sidebar.multiselect(
    "FIBO Modules",
    options=list(ALL_MODULES),
    default=list(ALL_MODULES),
    help="Select which FIBO modules to load. Empty = all modules.",
)
module_key = tuple(sorted(selected_modules)) if selected_modules else None

graph, querier = load_graph(module_key)

st.sidebar.markdown("---")

# Graph display settings
depth = st.sidebar.slider("Graph Depth (hops)", min_value=1, max_value=3, value=1)
physics = st.sidebar.checkbox("Enable Physics", value=True)

owl_enricher = load_owl_enricher()
show_owl = False
if owl_enricher is not None:
    show_owl = st.sidebar.checkbox("Show OWL Restrictions", value=True)
    st.sidebar.caption(f"OWL classes loaded: {owl_enricher.class_count:,}")

st.sidebar.markdown("---")

# Stats
stats = graph.validate()
st.sidebar.markdown(
    f"**Classes:** {stats['class_concepts']}  \n"
    f"**Properties:** {stats['property_concepts']}  \n"
    f"**Typed edges:** {stats['property_edges']}  \n"
    f"**Hierarchy edges:** {stats['hierarchy_edges']}  \n"
    f"**External:** {stats['external_concepts']}"
)

st.sidebar.markdown("---")

# GSQL export
gsql_text = export_gsql_schema(graph, graph_name="FIBOGraph")
st.sidebar.download_button(
    label="Download GSQL Schema",
    data=gsql_text,
    file_name="fibo_schema.gsql",
    mime="text/plain",
)

# Pydantic models export
pydantic_text = export_pydantic_models(
    graph,
    list(graph.class_concepts.keys()),
    owl_enricher=owl_enricher if show_owl else None,
)
st.sidebar.download_button(
    label="Download Pydantic Models",
    data=pydantic_text,
    file_name="fibo_models.py",
    mime="text/x-python",
)

# ── Main area ─────────────────────────────────────────────────────────

st.title("FIBO Semantic Graph Explorer")

# ── Search ────────────────────────────────────────────────────────────

search_query = st.text_input(
    "Search concepts",
    placeholder="e.g. person, credit card, payment, loan...",
)

if search_query:
    results = querier.search(search_query, limit=15)
    if results:
        for r in results:
            col_btn, col_info = st.columns([1, 5])
            with col_btn:
                if st.button(r["pref_label"], key=f"btn_{r['uri']}"):
                    st.session_state["selected_uri"] = r["uri"]
            with col_info:
                badge = "Class" if r["type"] == "ClassConcept" else "Property"
                st.caption(f"**{badge}** | {r['module']} | {r['definition'][:100]}")
    else:
        st.info("No results found.")

st.markdown("---")

# ── Graph visualization ──────────────────────────────────────────────

selected_uri = st.session_state.get("selected_uri")

if selected_uri:
    concept_data = graph.nx_graph.nodes.get(selected_uri, {})
    st.subheader(f"Graph: {concept_data.get('pref_label', selected_uri.rsplit('/', 1)[-1])}")

    nodes, edges = build_subgraph(graph, selected_uri, depth=depth)

    if nodes:
        config = Config(
            width="100%",
            height=500,
            directed=True,
            physics=physics,
            hierarchical=False,
        )

        clicked = agraph(nodes=nodes, edges=edges, config=config)

        # If user clicks a node in the graph, navigate to it
        if clicked and clicked != selected_uri and clicked in graph.nx_graph:
            st.session_state["selected_uri"] = clicked
            st.rerun()

    # ── Resolve panel ─────────────────────────────────────────────────

    st.markdown("---")
    resolution = querier.resolve(selected_uri)

    if "error" not in resolution:
        # Header info
        st.markdown(f"**{resolution['pref_label']}** &mdash; `{resolution['module']}`")
        st.markdown(f"*{resolution['definition']}*")
        st.caption(f"URI: `{resolution['uri']}`")

        col_left, col_right = st.columns(2)

        with col_left:
            # Outgoing properties
            out_props = resolution.get("outgoing_properties", [])
            if out_props:
                with st.expander(f"Outgoing Properties ({len(out_props)})", expanded=True):
                    for p in out_props:
                        target = p.get("target_label", p.get("target_uri", "").rsplit("/", 1)[-1])
                        if st.button(
                            f"{p['pref_label']} → {target}",
                            key=f"out_{p['property_uri']}",
                        ):
                            st.session_state["selected_uri"] = p["target_uri"]
                            st.rerun()
                        st.caption(p.get("definition", "")[:120])

            # Incoming properties
            in_props = resolution.get("incoming_properties", [])
            if in_props:
                with st.expander(f"Incoming Properties ({len(in_props)})"):
                    for p in in_props:
                        source = p.get("source_label", p.get("source_uri", "").rsplit("/", 1)[-1])
                        if st.button(
                            f"{source} → {p['pref_label']}",
                            key=f"in_{p['property_uri']}_{p.get('source_uri', '')}",
                        ):
                            st.session_state["selected_uri"] = p["source_uri"]
                            st.rerun()

        with col_right:
            # Hierarchy
            parents = resolution.get("parents", [])
            children = resolution.get("children", [])

            if parents:
                with st.expander(f"Parents ({len(parents)})", expanded=True):
                    for p in parents:
                        if st.button(p["pref_label"], key=f"par_{p['uri']}"):
                            st.session_state["selected_uri"] = p["uri"]
                            st.rerun()

            if children:
                with st.expander(f"Children ({len(children)})"):
                    for c in children:
                        if st.button(c["pref_label"], key=f"child_{c['uri']}"):
                            st.session_state["selected_uri"] = c["uri"]
                            st.rerun()

            # R2RML Mappings
            mappings = resolution.get("r2rml_mappings", [])
            if mappings:
                with st.expander(f"R2RML Mappings ({len(mappings)})", expanded=True):
                    for m in mappings:
                        st.markdown(f"**{m['label']}** (`{m['source_type']}`)")
                        if m.get("sql_query"):
                            st.code(m["sql_query"], language="sql")
                        if m.get("columns"):
                            for col in m["columns"]:
                                st.caption(
                                    f"`{col['column']}` → {col['property']} ({col.get('datatype', 'string')})"
                                )
        # ── OWL Restrictions panel ──────────────────────────────────
        if show_owl and owl_enricher is not None:
            st.markdown("---")
            all_restrictions = owl_enricher.get_restrictions(selected_uri)

            if all_restrictions:
                # Group restrictions by source class
                grouped: dict[str, list] = {}
                for r in all_restrictions:
                    key = r.source_class_label or r.source_class
                    grouped.setdefault(key, []).append(r)

                with st.expander(
                    f"OWL Restrictions ({len(all_restrictions)} total)",
                    expanded=True,
                ):
                    for class_label, restrictions in grouped.items():
                        is_inherited = restrictions[0].inherited
                        prefix = "Inherited" if is_inherited else "Direct"
                        st.markdown(
                            f"**{prefix} -- {class_label}** ({len(restrictions)})"
                        )
                        for r in restrictions:
                            target = r.target_label or r.datatype or "?"
                            card_str = ""
                            if r.cardinality is not None:
                                card_str = f" [{r.restriction_kind} {r.cardinality}]"
                            elif r.restriction_kind:
                                card_str = f" ({r.restriction_kind})"

                            st.markdown(
                                f"&nbsp;&nbsp;&nbsp;&nbsp;"
                                f"`{r.property_label}` &rarr; **{target}**{card_str}"
                            )
                        st.markdown("")

                # Parent chain summary
                chain = owl_enricher.get_parent_chain(selected_uri)
                if chain:
                    with st.expander(f"OWL Inheritance Chain ({len(chain)} levels)"):
                        for i, ancestor in enumerate(chain):
                            indent = "&nbsp;&nbsp;" * i
                            st.markdown(
                                f"{indent}**{ancestor['class_name']}** "
                                f"({ancestor['restriction_count']} restrictions)"
                            )
            else:
                st.caption("No OWL restrictions found for this concept.")

        # ── Pydantic Model Preview ─────────────────────────────────
        if selected_uri in graph.class_concepts:
            st.markdown("---")
            single_code = export_pydantic_models(
                graph,
                [selected_uri],
                owl_enricher=owl_enricher if show_owl else None,
                include_ancestors=False,
            )
            with st.expander("Pydantic Model Preview", expanded=False):
                st.code(single_code, language="python")
                pref = concept_data.get("pref_label", "model").replace(" ", "_")
                st.download_button(
                    label=f"Download {pref}.py",
                    data=single_code,
                    file_name=f"{pref}_model.py",
                    mime="text/x-python",
                    key=f"dl_pydantic_{selected_uri}",
                )

    else:
        st.warning(resolution["error"])

else:
    st.info("Search for a concept above to start exploring the graph.")
