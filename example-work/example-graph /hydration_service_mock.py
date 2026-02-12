import json
import datetime
from typing import List, Dict, Any

# ==============================================================================
# 1. Mock Infrastructure Clients
# ==============================================================================

class MockTigerGraphClient:
    """Simulates the Metadata-Only Graph."""
    
    def get_memory_definitions(self, agent_id: str, intent_uri: str) -> List[Dict]:
        """
        Simulates query: get_memory_definitions(agent_id, intent_uri)
        Returns: List of MemorySectionDefinition templates.
        """
        print(f"[Graph] Querying definitions for Agent='{agent_id}', Intent='{intent_uri}'...")
        
        # Mock Data matchine our Design
        if intent_uri == "chase-pay:BillPayInstruction":
            return [
                {
                    "context": "billpay",
                    "section": "payees_due",
                    "redis_key_template": "cust:{customer_id}:mem:payments:billpay:payees_due:v1",
                    "rml_mapping_uri": "http://example.com/rml#BillPayPayeesMapping",
                    "priority": 10,
                    "latency_class": "warm"
                },
                {
                    "context": "billpay",
                    "section": "payee_directory",
                    "redis_key_template": "cust:{customer_id}:mem:payments:billpay:payee_directory:v1",
                    "rml_mapping_uri": "http://example.com/rml#PayeeDirectoryMapping",
                    "ttl_seconds": 86400,
                    "priority": 20,
                    "latency_class": "cold"
                }
            ]
        return []

    def get_agent_manifest(self, agent_id: str) -> List[Dict]:
        """
        Fallback query to Graph if Redis manifest is missing.
        """
        print(f"[Graph] Fetching FULL MANIFEST for Agent='{agent_id}'...")
        return [
             {
                "context": "billpay",
                "section": "payees_due",
                "redis_key_template": "cust:{customer_id}:mem:payments:billpay:payees_due:v1",
                "rml_mapping_uri": "http://example.com/rml#BillPayPayeesMapping",
                "priority": 10,
                "latency_class": "warm"
            },
            {
                "context": "zelle",
                "section": "limits",
                "redis_key_template": "cust:{customer_id}:mem:chasepay:zelle:limits:v1",
                "rml_mapping_uri": "rml:zelle_limits_sql",
                "priority": 100,
                "latency_class": "hot"
            }
        ]

class MockRedisClient:
    """Simulates the Sharded Redis Cluster."""
    
    def __init__(self):
        # Pre-populated mock data
        self.store = {
            "sys:agent:ChasePay:manifest": {
                "freshness": "fresh",
                "data": [
                    {"context": "billpay", "section": "payees_due", "redis_key_template": "cust:{customer_id}:mem:payments:billpay:payees_due:v1", "rml_mapping_uri": "http://example.com/rml#BillPayPayeesMapping", "priority": 10, "latency_class": "warm"},
                    {"context": "zelle", "section": "limits", "redis_key_template": "cust:{customer_id}:mem:chasepay:zelle:limits:v1", "rml_mapping_uri": "rml:zelle_limits_sql", "priority": 100, "latency_class": "hot"}
                ]
            },
            "cust:12345:mem:payments:billpay:payees_due:v1": {
                "section_id": "billpay:payees_due",
                "freshness": "fresh", 
                "expires_at": (datetime.datetime.now() + datetime.timedelta(minutes=45)).isoformat(),
                "data": {"payees": [{"id": "p1", "name": "Generic Electric", "amount": 120.00}]}
            },
             "cust:12345:mem:chasepay:zelle:limits:v1": {
                "section_id": "zelle:limits",
                "freshness": "fresh",
                "expires_at": (datetime.datetime.now() + datetime.timedelta(minutes=5)).isoformat(),
                "data": {"daily": 5000.00, "remaining": 4500.00}
             }
        }

    def get(self, key: str):
        print(f"[Redis] GET {key}")
        return self.store.get(key)

    def mget(self, keys: List[str]) -> Dict[str, Any]:
        print(f"[Redis] MGET {keys}")
        return {k: self.store.get(k) for k in keys}

    def eval_lua_script(self, script: str, keys: List[str], args: List[str]):
        """
        Simulates Server-Side Lua Script Execution.
        In real life, this runs INSIDE Redis, avoiding network RTTs for intermediate steps.
        """
        print(f"[Redis] EVALSHA {script} KEYS={keys} ARGS={args}")
        
        # --- LUA SCRIPT LOGIC (Running on Server) ---
        
        # 1. Get Manifest (Local Memory Access)
        manifest_key = keys[0]
        customer_id = args[0]
        manifest = self.store.get(manifest_key) # Equivalent to redis.call('GET', KEYS[1])
        
        if not manifest:
            return {}

        # 2. Parse & Resolve Keys (Local CPU)
        resolved_keys = []
        structure_map = {} # Keep track of context/section for re-assembly
        
        definitions = manifest['data']
        hot_definitions = [d for d in definitions if d.get('priority', 0) >= 100 or d.get('latency_class') == 'hot']
        
        print(f"   [Lua] Resolved {len(hot_definitions)} Hot Keys internally.")
        
        for d in hot_definitions:
            r_key = d['redis_key_template'].replace("{customer_id}", customer_id)
            resolved_keys.append(r_key)
            structure_map[r_key] = {"ctx": d['context'], "sec": d['section']}
            
        # 3. MGET Data (Local Memory Access)
        # Equivalent to redis.call('MGET', unpack(resolved_keys))
        data_values = {k: self.store.get(k) for k in resolved_keys} 
        
        # 4. Assemble Response (Local CPU)
        result = {}
        for key, value in data_values.items():
            info = structure_map[key]
            ctx, sec = info['ctx'], info['sec']
            
            if ctx not in result: result[ctx] = {}
            if value:
                result[ctx][sec] = value
            else:
                 result[ctx][sec] = {"status": "error", "code": "sla_violation_missing_hot_data"} # Strict Latency Logic inside Lua
                 
        return result

# ==============================================================================
# 2. Architecture Components (Hydration Service)
# ==============================================================================

class HydrationService:
    def __init__(self):
        self.graph = MockTigerGraphClient()
        self.redis = MockRedisClient()

    def resolve_and_hydrate(self, agent_id: str, customer_id: str, intent_uri: str):
        print(f"\n--- Starting Hydration for {customer_id} (Intent: {intent_uri}) ---")
        print("1. Resolving Memory Templates from Graph...")
        definitions = self.graph.get_memory_definitions(agent_id, intent_uri)
        return self._execute_hydration(definitions, customer_id, agent_id, intent_uri)

    def hydrate_session(self, agent_id: str, customer_id: str):
        """
        NEW: Full Session Hydration (Login Event).
        Constraint: EXTREMELY LATENCY SENSITIVE. 
        Optimization: **ONE CALL** using Redis Lua Scripting (Server-Side Resolution).
        """
        print(f"\n--- Starting Session Hydration for {customer_id} (LOGIN EVENT) ---")
        
        # ONE NETWORK CALL: Execute Lua Script on Redis Server
        # The script does: GET Manifest -> Parse -> Generate Keys -> MGET -> Return
        print(f"1. Executing LUA SCRIPT on Redis (Single Round Trip)...")
        
        manifest_key = f"sys:agent:{agent_id}:manifest"
        
        # Script Logic (Simulated below in MockRedisClient.eval)
        # ARGV[1] = customer_id
        # KEYS[1] = manifest_key
        
        lua_result = self.redis.eval_lua_script(
            script="HYDRATE_SESSION_SCRIPT",
            keys=[manifest_key],
            args=[customer_id]
        )
        
        return self._envelope_response(lua_result, agent_id, customer_id, "SYSTEM:LOGIN")

    def _execute_hydration(self, definitions: List[Dict], customer_id: str, agent_id: str, intent: str, strict_latency: bool = False):
        # Step 2: Runtime Key Generation
        print("2. Generating Runtime Keys...")
        resolved_sections = []
        redis_keys_to_fetch = []
        
        for p in definitions:
            # Interpolate Template
            runtime_key = p['redis_key_template'].format(customer_id=customer_id)
            p['runtime_key'] = runtime_key
            
            resolved_sections.append(p)
            redis_keys_to_fetch.append(runtime_key)
            
        # Step 3: Data Fetch (Redis)
        print("3. Fetching Data from Redis...")
        redis_data = self.redis.mget(redis_keys_to_fetch)
        
        # Step 4: Assembly & Freshness Check
        print("4. Assembling Agent Memory...")
        memory_context = {}
        
        for section in resolved_sections:
            key = section['runtime_key']
            ctx_name = section['context']
            sec_name = section['section']
            
            payload = redis_data.get(key)
            
            if ctx_name not in memory_context:
                memory_context[ctx_name] = {}
                
            if payload:
                # HIT
                print(f"   -> {sec_name}: HIT (Freshness: {payload['freshness']})")
                memory_context[ctx_name][sec_name] = payload
            else:
                # MISS
                msg = "MISS"
                if strict_latency:
                    # Logic: In strict latency, a MISS is an SLA violation because it SHOULD have been proactive.
                    # We do NOT block/wait. We return NULL/Error and fire an async repair.
                    print(f"   -> {sec_name}: MISS (SLA VIOLATION - EXPECTED HOT)")
                    memory_context[ctx_name][sec_name] = {"status": "error", "code": "sla_violation_missing_hot_data"}
                else:
                    # Standard Intent: We can tolerate 'loading' state
                    print(f"   -> {sec_name}: MISS (Loading...)")
                    memory_context[ctx_name][sec_name] = {"status": "loading", "retry_after_ms": 100}

                # Always fire Async Repair (Fire & Forget)
                print(f"      [Async Trigger] Publishing to Kafka: topic='aom.refresh' payload={{'rml': '{section['rml_mapping_uri']}', 'cust': '{customer_id}'}}")

        # Final Object
        agent_memory = {
            "agent_id": agent_id,
            "customer_id": customer_id,
            "intent": intent,
            "event_type": "SESSION_INIT" if intent == "SYSTEM:LOGIN" else "INTENT_RESOLVED",
            "generated_at": datetime.datetime.now().isoformat(),
            "memory_context": memory_context
        }
        
        return agent_memory
        
    def _envelope_response(self, data: Dict, agent_id: str, customer_id: str, intent: str):
         return {
            "agent_id": agent_id,
            "customer_id": customer_id,
            "intent": intent,
            "event_type": "SESSION_INIT",
            "generated_at": datetime.datetime.now().isoformat(),
            "memory_context": data
        }

# ==============================================================================
# 3. API Layer (The Interface)
# ==============================================================================

class SemanticMemoryAPI:
    """
    Simulates the REST API Container (e.g., FastAPI/Flask).
    This is what the Agent Orchestrator or Login Service calls.
    """
    def __init__(self):
        self.service = HydrationService()

    def post_session_init(self, request_body: Dict):
        """
        POST /api/v1/sessions/init
        """
        agent_id = request_body.get("agent_id")
        customer_id = request_body.get("customer_id")
        
        print(f"\n[API] Received POST /sessions/init for Agent={agent_id}, Cust={customer_id}")
        
        # 1. Update Session Context (Optional)
        # 2. Call Service to Hydrate Memory
        response = self.service.hydrate_session(agent_id, customer_id)
        
        return {
            "status": "success",
            "data": response
        }

# ==============================================================================
# 4. Simulation Run
# ==============================================================================

if __name__ == "__main__":
    # Simulate the Application Server
    api = SemanticMemoryAPI()
    
    # Client (e.g., Mobile App or Orchestrator) makes the call
    client_request = {
        "agent_id": "ChasePay",
        "customer_id": "12345",
        "device_id": "iphone-12-pro"
    }
    
    print("Testing API Integration for Login...")
    api_response = api.post_session_init(client_request)
    
    print("\n--- API Response (HTTP 200) ---")
    print(json.dumps(api_response, indent=2))
