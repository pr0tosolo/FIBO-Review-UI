import streamlit as st
import os
import json
import datetime
import networkx as nx
from streamlit_agraph import agraph, Node, Edge, Config
import graph_utils

# Page Config
st.set_page_config(layout="wide", page_title="Ontology Viewer & Manifest Builder")

# --- Constants & State ---
ONTOLOGY_PATH = os.path.join(os.path.dirname(__file__), "..", "Ontology_instance.ttl")

if 'manifest' not in st.session_state:
    st.session_state['manifest'] = {
        "customer_id": "12345", # Default
        "generated_at": datetime.datetime.now().isoformat(),
        "contexts": {}
    }

# --- Sidebar ---
st.sidebar.title("Configuration")

# APP MODE
APP_MODE = st.sidebar.radio("App Mode", ["Graph Explorer", "MCP Service Config"])

st.sidebar.markdown("---")

# Load Graph
@st.cache_resource
def get_graph_data(path):
    g = graph_utils.load_graph(path)
    nx_graph = graph_utils.build_network_graph(g)
    return g, nx_graph

# File Selection
st.sidebar.subheader("Data Source")
available_files = [f for f in os.listdir(os.path.join(os.path.dirname(__file__), "..")) if f.endswith(".ttl")]
selected_file = st.sidebar.selectbox("Select Ontology File", available_files, index=available_files.index("Ontology_instance.ttl") if "Ontology_instance.ttl" in available_files else 0)
CURRENT_ONTOLOGY_PATH = os.path.join(os.path.dirname(__file__), "..", selected_file)

rdf_graph, nx_graph = get_graph_data(CURRENT_ONTOLOGY_PATH)

if APP_MODE == "Graph Explorer":
    # Visualization Settings
    st.sidebar.subheader("Layer Visibility")
    SHOW_BIZ = st.sidebar.checkbox("Show Business Layer (Blue)", value=True)
    SHOW_OPS = st.sidebar.checkbox("Show Operations Layer (Green)", value=True)
    SHOW_MEM = st.sidebar.checkbox("Show Memory Layer (Purple)", value=True)

    st.sidebar.subheader("Graph Settings")
    PHYSICS = st.sidebar.checkbox("Enable Physics", value=True)
    DIRECTED = st.sidebar.checkbox("Directed Edges", value=True)

    # --- Main Area ---
    st.title("Knowledge Graph & Manifest Builder")
    st.markdown(f"**Loaded Ontology:** `{os.path.abspath(CURRENT_ONTOLOGY_PATH)}`")

    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("Graph Visualization")
        
        # Convert NetworkX to AGraph Nodes/Edges
        nodes = []
        edges = []
        
        # Theme colors for the new Namespaces
        COLOR_BIZ = "#3498DB"     # Blue
        COLOR_FEATURE = "#E67E22" # Orange
        COLOR_OPS = "#27AE60"     # Green
        COLOR_MEM = "#9B59B6"     # Purple
        COLOR_OTHER = "#95A5A6"   # Gray
        
        visible_node_ids = set()

        for n_id, attrs in nx_graph.nodes(data=True):
            group = attrs.get('group', 'Other')
            
            # Visibility Filter
            if group == "Business" and not SHOW_BIZ: continue
            if group == "Operations" and not SHOW_OPS: continue
            if group == "Memory" and not SHOW_MEM: continue
            
            visible_node_ids.add(n_id)
            
            label = attrs.get('label', n_id)
            rdf_type = attrs.get('rdf_type', '')
            
            color = COLOR_OTHER
            if group == "Business":
                # Highlight Features in Orange
                if "Feature" in label or "Feature" in rdf_type:
                    color = COLOR_FEATURE
                else:
                    color = COLOR_BIZ
            elif group == "Operations": color = COLOR_OPS
            elif group == "Memory": color = COLOR_MEM
                
            nodes.append(Node(id=n_id, label=label, size=25, color=color, title=attrs.get('title')))
            
        for u, v, attrs in nx_graph.edges(data=True):
            # Only show edges if both endpoints are visible
            if u in visible_node_ids and v in visible_node_ids:
                edges.append(Edge(source=u, target=v, label=attrs.get('label', ''), type="CURVE_SMOOTH"))

        config = Config(
            width="100%",
            height=600,
            directed=DIRECTED, 
            physics=PHYSICS, 
            hierarchical=False,
        )

        # Render Graph
        selected_node_id = agraph(nodes=nodes, edges=edges, config=config)

    with col2:
        st.subheader("Manifest Editor")
        
        # Smart Data Extraction
        auto_data = {}
        if selected_node_id:
            # If it's a Business node, try to traverse downstream
            if "/biz#" in selected_node_id or "/biz" in selected_node_id:
                with st.spinner("Analyzing graph context..."):
                    auto_data = graph_utils.get_feature_context(rdf_graph, selected_node_id)
                    if auto_data.get('memory_sections'):
                        st.success(f"Found {len(auto_data['memory_sections'])} linked Memory Sections!")
                    elif auto_data.get('knowledge_packs'):
                        st.warning("Found Knowledge Packs but no Memory Sections yet.")

        # Form to Add Section
        with st.form("add_section_form"):
            st.markdown("### Add Memory Section")
            
            if selected_node_id:
                 selected_label = graph_utils.simplify_uri(selected_node_id)
                 st.info(f"Selected: **{selected_label}**")
            else:
                 st.write("Select a node (Biz/Ops/Mem) to build manifest.")

            # Default Values mapping from Auto-Data
            ms_list = auto_data.get('memory_sections', [])
            kp_list = auto_data.get('knowledge_packs', [])
            
            first_ms = ms_list[0] if ms_list else {}
            first_kp = kp_list[0] if kp_list else {}
            
            # Safe access for nested source metadata
            first_ls = first_kp.get('logical_sources', [{}])[0] if first_kp.get('logical_sources') else {}
            source_sla = first_ls.get('source', {}).get('sla_ms', 200)

            # Heuristics for context/section name
            h_ctx = first_ms.get('section_id', "").split('.')[0] if first_ms.get('section_id') else ""
            h_sec = first_ms.get('section_id', "").split('.')[-1] if first_ms.get('section_id') else ""
            
            if not h_ctx and selected_label:
                if "Zelle" in selected_label: h_ctx = "zelle"
                elif "BillPay" in selected_label: h_ctx = "billpay"

            if not auto_data.get('memory_sections') and not auto_data.get('knowledge_packs') and selected_node_id and "/biz" in selected_node_id:
                 st.warning("⚠️ No Semantic model has been configured for this attribute.")

            ctx_name = st.text_input("Context", value=h_ctx)
            sec_name = st.text_input("Section Name", value=h_sec)
            stable_uri = st.text_input("Stable URI", value=first_ms.get('stable_uri', f"urn:chase:mem:payments:{ctx_name}:{sec_name}"))

            c1, c2 = st.columns(2)
            with c1:
                ttl = st.number_input("TTL (sec)", value=first_ms.get('ttl_seconds', 300))
                sla = st.number_input("SLA (ms)", value=first_ms.get('sla_ms', source_sla))
            with c2:
                latency = st.selectbox("Latency Class", ["hot", "warm", "cold"], 
                                       index=["hot", "warm", "cold"].index(first_ms.get('latency_class', 'hot')) if first_ms.get('latency_class') in ["hot", "warm", "cold"] else 0)
                version = st.text_input("Schema Version", value=first_ms.get('schema_version', "v1"))
                
            kp_ref = st.text_input("KnowledgePack Reference", value=first_kp.get('uri', ""))
            
            # Add additional metadata if smart-extracted
            include_full_ops = st.checkbox("Include Full Ops Metadata", value=True)
            
            submitted = st.form_submit_button("Add to Manifest")
            
            if submitted:
                if not ctx_name or not sec_name:
                    st.error("Context and Section Name are required.")
                else:
                    manifest = st.session_state['manifest']
                    if ctx_name not in manifest['contexts']:
                        manifest['contexts'][ctx_name] = {"sections": {}}
                    
                    entry = {
                        "stable_uri": stable_uri,
                        "ttl_seconds": ttl,
                        "sla_ms": sla,
                        "latency_class": latency,
                        "schema_version": version,
                    }
                    
                    if include_full_ops and auto_data:
                        entry["ops_metadata"] = auto_data
                        
                    manifest['contexts'][ctx_name]['sections'][sec_name] = entry
                    st.session_state['manifest'] = manifest
                    st.success(f"Added {ctx_name}/{sec_name} to Manifest")
                    st.rerun()

    st.markdown("---")
    col_m1, col_m2 = st.columns(2)

    with col_m1:
        st.subheader("Current Manifest (Global JSON)")
        st.json(st.session_state['manifest'], expanded=True)
        
        # Export and Clear Buttons in a row
        c1, c2, _ = st.columns([1, 1, 1])
        with c1:
            manifest_json = json.dumps(st.session_state['manifest'], indent=2)
            st.download_button(
                label="Download JSON",
                data=manifest_json,
                file_name="agent_manifest.json",
                mime="application/json"
            )
        with c2:
            if st.button("Clear Manifest"):
                st.session_state['manifest'] = {
                    "customer_id": "1245",
                    "generated_at": datetime.datetime.now().isoformat(),
                    "contexts": {}
                }
                st.rerun()

    with col_m2:
        st.subheader("EnrichMCP Entity Preview")
        if selected_node_id:
            with st.spinner("Generating EnrichMCP model..."):
                mcp_code = graph_utils.generate_enrich_mcp_code(rdf_graph, selected_node_id)
                if mcp_code:
                    st.code(mcp_code, language="python")
                    st.download_button(
                        label="Download enrich_models.py",
                        data=mcp_code,
                        file_name="enrich_models.py",
                        mime="text/x-python"
                    )
                else:
                    st.info("No entity mapping available for this node.")
        else:
            st.write("Select a Product or Feature in the graph to see EnrichMCP code.")

elif APP_MODE == "MCP Service Config":
    st.title("EnrichMCP Service Configuration")
    
    st.markdown("""
    Configure your **Agent Service** here. Select the domain products you wish to expose 
    to your AI agents, configure resource connections, and generate a production-ready `server.py`.
    """)
    st.markdown("---")
    
    with st.form("mcp_config_form"):
        st.subheader("1. Service Identity")
        app_name = st.text_input("App Name (Agent Service Name)", value="PaymentsAgentService")
        
        st.subheader("2. Scope Selection (Products)")
        
        # Identify all Product nodes
        import rdflib
        BIZ = rdflib.Namespace("https://example.com/ontology/biz#")
        products = []
        for s, p, o in rdf_graph.triples((None, rdflib.RDF.type, BIZ.Product)):
            label = graph_utils.simplify_uri(s, rdf_graph)
            products.append((str(s), label))
            
        product_options = {p[1]: p[0] for p in products}
        selected_products = st.multiselect("Select Products to Expose", options=list(product_options.keys()), default=list(product_options.keys()))
        selected_product_uris = [product_options[k] for k in selected_products]
        
        st.subheader("3. Resource Configuration")
        c1, c2 = st.columns(2)
        with c1:
            redis_host = st.text_input("Redis Host", value="localhost")
        with c2:
            redis_port = st.number_input("Redis Port", value=6379)
            
        submitted = st.form_submit_button("Generate Server Code")
        
        if submitted:
            config = {
                "app_name": app_name,
                "redis_host": redis_host,
                "redis_port": redis_port
            }
            with st.spinner("Generating full server.py..."):
                server_code = graph_utils.generate_mcp_server(rdf_graph, selected_product_uris, config)
                st.session_state['server_code'] = server_code
                st.success("Server code generated successfully!")

    if 'server_code' in st.session_state:
        st.markdown("### Generated Server Code")
        st.code(st.session_state['server_code'], language="python")
        st.download_button(
            label="Download server.py",
            data=st.session_state['server_code'],
            file_name="server.py",
            mime="text/x-python"
        )
