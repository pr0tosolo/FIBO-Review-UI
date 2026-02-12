import rdflib
from rdflib.namespace import RDF, RDFS, OWL, XSD
import networkx as nx
from rdflib import Namespace

def load_graph(file_path):
    """
    Parses the TTL file and returns an rdflib Graph object.
    """
    g = rdflib.Graph()
    g.parse(file_path, format="turtle")
    return g

def get_namespaces(g):
    """
    Returns a dict of prefix -> namespace URI.
    """
    return {prefix: str(uri) for prefix, uri in g.namespaces()}

def simplify_uri(uri_ref, g=None):
    """
    Tries to shorten a URI to a prefix:name using the graph's namespace manager.
    Fallback to the fragment or last segment of the path.
    """
    if not isinstance(uri_ref, rdflib.URIRef):
        return str(uri_ref)
    
    if g:
        try:
            return g.namespace_manager.qname(uri_ref)
        except:
            pass
            
    # Fallback splitting
    s = str(uri_ref)
    if '#' in s:
        return s.split('#')[-1]
    return s.split('/')[-1]

def get_node_group(uri_str):
    uri_lower = uri_str.lower()
    if "/biz" in uri_lower or "#biz" in uri_lower or uri_lower.startswith("biz:"):
        return "Business"
    elif "/ops" in uri_lower or "#ops" in uri_lower or uri_lower.startswith("ops:"):
        return "Operations"
    elif "/mem" in uri_lower or "#mem" in uri_lower or uri_lower.startswith("mem:"):
        return "Memory"
    return "Other"

def build_network_graph(g, sub_only=False):
    """
    Converts the rdflib graph into a NetworkX graph or similar structure
    suitable for visualization.
    """
    nx_graph = nx.DiGraph()
    
    # Add Nodes (Classes & Instances)
    # We want to show everything that is a subject in a triple, or at least Classes and named Individuals.
    
    # 1. Classes
    for s, p, o in g.triples((None, RDF.type, OWL.Class)):
        label = simplify_uri(s, g)
        group = get_node_group(str(s))
        nx_graph.add_node(str(s), label=label, title=str(s), group=group, type="Class")

    # 2. Named Individuals (Instances)
    for s, p, o in g.triples((None, RDF.type, None)):
        if o not in [OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, RDF.Property, OWL.Ontology]:
             label = simplify_uri(s, g)
             group = get_node_group(str(s))
             rdf_type = simplify_uri(o, g)
             if not nx_graph.has_node(str(s)):
                 nx_graph.add_node(str(s), label=label, title=str(s), group=group, type="Instance", rdf_type=rdf_type)

    # Add Edges
    # 1. rdfs:subClassOf
    for s, p, o in g.triples((None, RDFS.subClassOf, None)):
        if isinstance(o, rdflib.URIRef):
             nx_graph.add_edge(str(s), str(o), label="subClassOf", type="hierarchy")

    # 2. Object Properties (relationships)
    for s, p, o in g.triples((None, None, None)):
        # Skip type definitions and schema definitions
        if p in [RDF.type, RDFS.subClassOf, RDFS.domain, RDFS.range]:
            continue
            
        if isinstance(o, rdflib.URIRef):
            prop_label = simplify_uri(p, g)
            
            # Ensure nodes exist
            if not nx_graph.has_node(str(s)):
                 nx_graph.add_node(str(s), label=simplify_uri(s, g), group=get_node_group(str(s)))
            if not nx_graph.has_node(str(o)):
                 nx_graph.add_node(str(o), label=simplify_uri(o, g), group=get_node_group(str(o)))
                 
            nx_graph.add_edge(str(s), str(o), label=prop_label, type="property")

    return nx_graph

def get_feature_context(g, feature_uri):
    """
    Traverses the RDF graph from a business feature to its knowledge pack,
    logical sources, and memory sections.
    Returns a dictionary of all found metadata.
    """
    from rdflib import URIRef
    from rdflib.namespace import RDF, RDFS
    
    # Define Namespaces internally for convenience
    BIZ = rdflib.Namespace("https://example.com/ontology/biz#")
    OPS = rdflib.Namespace("https://example.com/ontology/ops#")
    MEM = rdflib.Namespace("https://example.com/ontology/mem#")
    
    f_uri = URIRef(feature_uri)
    context = {
        "feature_uri": feature_uri,
        "feature_label": simplify_uri(f_uri, g),
        "knowledge_packs": [],
        "memory_sections": []
    }
    
    # 1. Find Knowledge Packs
    for kp in g.objects(f_uri, OPS.hasKnowledgePack):
        kp_data = {
            "uri": str(kp),
            "label": simplify_uri(kp, g),
            "logical_sources": [],
            "dataset": str(list(g.objects(kp, OPS.outputDataset))[0]) if list(g.objects(kp, OPS.outputDataset)) else None
        }
        
        # Find Logical Sources for this KP
        for ls in g.objects(kp, OPS.hasLogicalSource):
            ls_data = {
                "uri": str(ls),
                "label": simplify_uri(ls, g),
                "iterator": str(list(g.objects(ls, OPS.iterator))[0]) if list(g.objects(ls, OPS.iterator)) else None,
                "reference_formulation": str(list(g.objects(ls, OPS.referenceFormulation))[0]) if list(g.objects(ls, OPS.referenceFormulation)) else None,
            }
            # Find Source (Endpoint/DB)
            for src in g.objects(ls, OPS.source):
                ls_data["source"] = {
                    "uri": str(src),
                    "label": simplify_uri(src, g),
                    "endpoint": str(list(g.objects(src, OPS.endpoint))[0]) if list(g.objects(src, OPS.endpoint)) else None,
                    "system": str(list(g.objects(src, OPS.system))[0]) if list(g.objects(src, OPS.system)) else None,
                    "sla_ms": int(list(g.objects(src, OPS.slaMs))[0]) if list(g.objects(src, OPS.slaMs)) else None,
                    "latency_class": simplify_uri(list(g.objects(src, OPS.latencyClass))[0]) if list(g.objects(src, OPS.latencyClass)) else None
                }
            kp_data["logical_sources"].append(ls_data)
        
        context["knowledge_packs"].append(kp_data)
        
        # 2. Find Memory Sections for this Knowledge Pack
        for ms in g.subjects(MEM.forKnowledgePack, kp):
            ms_data = {
                "uri": str(ms),
                "label": simplify_uri(ms, g),
                "section_id": str(list(g.objects(ms, MEM.sectionId))[0]) if list(g.objects(ms, MEM.sectionId)) else None,
                "stable_uri": str(list(g.objects(ms, MEM.stableURI))[0]) if list(g.objects(ms, MEM.stableURI)) else None,
                "sla_ms": int(list(g.objects(ms, MEM.slaMs))[0]) if list(g.objects(ms, MEM.slaMs)) else None,
                "latency_class": simplify_uri(list(g.objects(ms, MEM.latencyClass))[0]) if list(g.objects(ms, MEM.latencyClass)) else None,
                "schema_version": str(list(g.objects(ms, MEM.schemaVersion))[0]) if list(g.objects(ms, MEM.schemaVersion)) else None,
                "data_preview": str(list(g.objects(ms, MEM.data))[0])[:100] if list(g.objects(ms, MEM.data)) else None
            }
            context["memory_sections"].append(ms_data)
            
    return context

def generate_enrich_mcp_code(g, selected_uri):
    """
    Generates Python code for EnrichMCP based on the selected node (Product or Feature).
    Translates ontology structure into Entites, Fields, and Relationships.
    """
    from rdflib import URIRef
    from rdflib.namespace import RDF, RDFS, OWL
    
    BIZ = rdflib.Namespace("https://example.com/ontology/biz#")
    OPS = rdflib.Namespace("https://example.com/ontology/ops#")
    MEM = rdflib.Namespace("https://example.com/ontology/mem#")

    selected_ref = URIRef(selected_uri)
    
    # Identify if it's a Product or Feature
    types = list(g.objects(selected_ref, RDF.type))
    is_product = BIZ.Product in types
    is_feature = BIZ.Feature in types
    
    code_lines = [
        "from datetime import datetime",
        "from enum import Enum",
        "from typing import Optional, List",
        "from enrichmcp import EnrichModel, Relationship",
        "from pydantic import Field",
        "",
        "# Generated from Semantic Engine Ontology",
        "app = EnrichModel() # Placeholder for the app instance",
        ""
    ]

    def clean_name(uri):
        name = simplify_uri(uri, g)
        # Remove suffixes like 'Product', 'Feature', 'Term'
        for suffix in ["Product", "Feature", "Term", "LoB"]:
            if name.endswith(suffix) and name != suffix:
                name = name[:-len(suffix)]
        return name

    def to_snake_case(name):
        import re
        s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
        return re.sub('([a-z0-0])([A-Z])', r'\1_\2', s1).lower()

    entities_to_generate = []
    
    if is_product:
        product_name = clean_name(selected_ref)
        features = list(g.objects(selected_ref, BIZ.hasFeature))
        entities_to_generate.append({
            "uri": selected_ref,
            "name": product_name,
            "type": "Product",
            "features": features
        })
        for f in features:
            entities_to_generate.append({
                "uri": f,
                "name": clean_name(f),
                "type": "Feature"
            })
    elif is_feature:
        entities_to_generate.append({
            "uri": selected_ref,
            "name": clean_name(selected_ref),
            "type": "Feature"
        })

    for entity in entities_to_generate:
        e_uri = entity["uri"]
        e_name = entity["name"]
        e_type = entity["type"]
        description = str(list(g.objects(e_uri, RDFS.label))[0]) if list(g.objects(e_uri, RDFS.label)) else f"{e_name} {e_type}"

        code_lines.append(f"@app.entity")
        code_lines.append(f"class {e_name}(EnrichModel):")
        code_lines.append(f'    """{description}"""')
        code_lines.append("")

        # Add Terms as Fields
        terms = list(g.objects(e_uri, BIZ.hasTerm))
        if terms:
            code_lines.append("    # Fields (Business Terms)")
            for t in terms:
                t_name = to_snake_case(clean_name(t))
                t_label = str(list(g.objects(t, RDFS.label))[0]) if list(g.objects(t, RDFS.label)) else clean_name(t)
                
                # Check for physicalization (Resources)
                physical = list(g.objects(t, OPS.hasPhysical))
                resource_info = ""
                if physical:
                    dataset = list(g.objects(physical[0], OPS.inDataset))
                    if dataset:
                        source = list(g.objects(dataset[0], OPS.inSource))
                        if source:
                            endpoint = list(g.objects(source[0], OPS.endpoint))
                            if endpoint:
                                resource_info = f" (Mapped to: {endpoint[0]})"
                
                code_lines.append(f'    {t_name}: Optional[str] = Field(description="{t_label}{resource_info}")')
            code_lines.append("")

        # Add Features as Relationships
        if "features" in entity and entity["features"]:
            code_lines.append("    # Relationships (Product Features)")
            for f in entity["features"]:
                f_name = clean_name(f)
                code_lines.append(f'    {to_snake_case(f_name)}: list["{f_name}"] = Relationship(description="Direct product feature")')
            code_lines.append("")
        
        # Add Knowledge Pack Metadata
        kps = list(g.objects(e_uri, OPS.hasKnowledgePack))
        if kps:
            code_lines.append("    # Metadata (Operational Context)")
            for kp in kps:
                ls = list(g.objects(kp, OPS.hasLogicalSource))
                if ls:
                    src = list(g.objects(ls[0], OPS.source))
                    if src:
                        sla = list(g.objects(src[0], OPS.slaMs))
                        lat = list(g.objects(src[0], OPS.latencyClass))
                        if sla:
                            code_lines.append(f'    # SLA: {sla[0]}ms, Latency: {simplify_uri(lat[0], g) if lat else "N/A"}')
            code_lines.append("")

    return "\n".join(code_lines)

def generate_mcp_server(g, product_uris, config):
    """
    Generates a full server.py for an EnrichMCP service.
    
    Args:
        g: rdflib Graph
        product_uris: List of URIs (strings) for the selected Products to expose.
        config: Dict containing 'app_name', 'redis_host', 'redis_port'.
    """
    from rdflib import URIRef
    from rdflib.namespace import RDF, RDFS
    
    BIZ = rdflib.Namespace("https://example.com/ontology/biz#")
    
    app_name = config.get("app_name", "MyAgentService")
    redis_url = f"redis://{config.get('redis_host', 'localhost')}:{config.get('redis_port', 6379)}"
    
    # 1. Imports and Setup
    lines = [
        "import asyncio",
        "from contextlib import asynccontextmanager",
        "from typing import Optional, List",
        "from enrichmcp import EnrichModel, Relationship",
        "from fastmcp import Context",
        "from pydantic import Field",
        "import redis.asyncio as redis",
        "",
        "# --- Lifespan & Context ---",
        "@asynccontextmanager",
        "async def lifespan(app: EnrichModel):",
        f'    """Lifespan context for {app_name}."""',
        f'    r = redis.from_url("{redis_url}", decode_responses=True)',
        "    yield {'redis': r}",
        "    await r.close()",
        "",
        f'app = EnrichModel(name="{app_name}", lifespan=lifespan)',
        ""
    ]
    
    # 2. Entity Generation (Products + their Features)
    # We iterate over selected products, and for each, find its features.
    
    # Helper to clean names (reused logic, but concise here)
    def clean_name(uri):
        s = str(uri)
        if '#' in s: s = s.split('#')[-1]
        else: s = s.split('/')[-1]
        for suffix in ["Product", "Feature", "Term", "LoB"]:
            if s.endswith(suffix) and s != suffix:
                s = s[:-len(suffix)]
        return s

    def to_snake_case(name):
        import re
        s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
        return re.sub('([a-z0-0])([A-Z])', r'\1_\2', s1).lower()

    # Track generated classes to avoid duplicates
    generated_uris = set()
    
    # Collect all entities to generate
    entities_to_proc = []
    
    for p_uri_str in product_uris:
        p_uri = URIRef(p_uri_str)
        if p_uri in generated_uris: continue
        
        # Add Product
        features = list(g.objects(p_uri, BIZ.hasFeature))
        entities_to_proc.append({
            "uri": p_uri,
            "name": clean_name(p_uri),
            "type": "Product",
            "features": features
        })
        generated_uris.add(p_uri)
        
        # Add its Features
        for f in features:
            if f not in generated_uris:
                entities_to_proc.append({
                    "uri": f,
                    "name": clean_name(f),
                    "type": "Feature"
                })
                generated_uris.add(f)

    # Generate Classes
    for entity in entities_to_proc:
        e_uri = entity["uri"]
        e_name = entity["name"]
        description = str(list(g.objects(e_uri, RDFS.label))[0]) if list(g.objects(e_uri, RDFS.label)) else f"{e_name}"
        
        lines.append(f"@app.entity")
        lines.append(f"class {e_name}(EnrichModel):")
        lines.append(f'    """{description}"""')
        
        # Terms -> Fields
        terms = list(g.objects(e_uri, BIZ.hasTerm))
        if terms:
            for t in terms:
                t_name = to_snake_case(clean_name(t))
                t_label = str(list(g.objects(t, RDFS.label))[0]) if list(g.objects(t, RDFS.label)) else clean_name(t)
                lines.append(f'    {t_name}: Optional[str] = Field(description="{t_label}")')
        
        # Features -> Relationships (if Product)
        if entity["type"] == "Product" and entity["features"]:
             for f in entity["features"]:
                f_name = clean_name(f)
                lines.append(f'    {to_snake_case(f_name)}: list["{f_name}"] = Relationship(description="Feature of {e_name}")')
        
        # Pass if empty
        if not terms and (entity["type"] != "Product" or not entity["features"]):
            lines.append("    pass")
            
        lines.append("")

    # 3. Retrievers (Entry Points)
    lines.append("# --- Entry Points ---")
    
    # Generic Context Retriever
    lines.append("@app.retrieve")
    lines.append("async def get_context(customer_id: str, ctx: Context) -> dict:")
    lines.append('    """Retrieve full context summary from Redis."""')
    lines.append('    r = ctx.request_context.lifespan_context["redis"]')
    lines.append('    # Example: fetch a summary key')
    lines.append('    data = await r.get(f"customer:{customer_id}:summary")')
    lines.append('    return {"customer_id": customer_id, "summary": data}')
    lines.append("")

    # Specific Retrievers for each selected Product
    for p_uri_str in product_uris:
        p_name = clean_name(URIRef(p_uri_str))
        func_name = to_snake_case(p_name)
        
        lines.append("@app.retrieve")
        lines.append(f"async def get_{func_name}(customer_id: str, ctx: Context) -> {p_name}:")
        lines.append(f'    """Fetch {p_name} data for a customer."""')
        lines.append('    r = ctx.request_context.lifespan_context["redis"]')
        lines.append(f'    # Logic to hydrate {p_name} from Redis keys')
        lines.append(f'    # e.g. await r.get(f"{{customer_id}}:{func_name}")')
        lines.append(f'    return {p_name}() # Placeholder return')
        lines.append("")

    # 4. Main Execution
    lines.append("if __name__ == '__main__':")
    lines.append("    app.run()")

    return "\n".join(lines)
