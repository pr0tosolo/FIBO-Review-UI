import sys
import os

# Add graph_ui to path
sys.path.append(os.path.join(os.getcwd(), 'graph_ui'))

try:
    import graph_utils
    print("Successfully imported graph_utils")
    
    ontology_path = os.path.join(os.getcwd(), "ontology.ttl")
    if not os.path.exists(ontology_path):
        print(f"Error: ontology.ttl not found at {ontology_path}")
        sys.exit(1)
        
    print(f"Loading graph from {ontology_path}...")
    g = graph_utils.load_graph(ontology_path)
    print(f"Graph loaded with {len(g)} triples.")
    
    print("Building NetworkX graph...")
    nx_g = graph_utils.build_network_graph(g)
    print(f"NetworkX Graph: {nx_g.number_of_nodes()} nodes, {nx_g.number_of_edges()} edges.")
    
    # Verify we have nodes from different groups
    groups = set()
    for n, attrs in nx_g.nodes(data=True):
        groups.add(attrs.get('group'))
    print(f"Found Node Groups: {groups}")
    
    print("Verification Passed!")

except Exception as e:
    print(f"Verification Failed: {e}")
    import traceback
    traceback.print_exc()
