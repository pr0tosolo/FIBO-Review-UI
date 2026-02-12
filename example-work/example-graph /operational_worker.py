import json
import time
import datetime
import random
from typing import Dict, List, Any

# ==============================================================================
# 1. Mock Infrastructure
# ==============================================================================

class MockRedisCluster:
    """Shared Redis Interface (Singleton simulation for this script)."""
    _store = {}

    @classmethod
    def write(cls, key: str, value: Dict, ttl_seconds: int):
        expires_at = datetime.datetime.now() + datetime.timedelta(seconds=ttl_seconds)
        cls._store[key] = {
            "data": value,
            "expires_at": expires_at,
            "freshness": "fresh"
        }
        print(f"[Redis] SET {key} (TTL={ttl_seconds}s)")

    @classmethod
    def get(cls, key: str):
        return cls._store.get(key)

class MockRMLProcessor:
    """Simulates the SQL->JSON transformation."""
    
    def execute(self, rml_uri: str, customer_id: str) -> Dict:
        print(f"   [RML] Executing map '{rml_uri}' for Cust='{customer_id}'...")
        # Simulate network latency
        time.sleep(0.1) 
        
        # Mock Data Sources
        if "limits" in rml_uri:
            return {
                "daily_limit": 5000.00,
                "remaining": 4500.00,
                "source": "CoreBanking",
                "gen_ts": datetime.datetime.now().isoformat()
            }
        elif "payees" in rml_uri:
             return {
                "payees": [
                    {"name": "Landlord", "id": "p1"},
                    {"name": "Utility Co", "id": "p2"}
                ],
                "source": "PaymentGateway",
                "gen_ts": datetime.datetime.now().isoformat()
            }
        return {"error": "unknown_map"}

# ==============================================================================
# 2. Operational Worker (The Core Engine)
# ==============================================================================

class OperationalWorker:
    def __init__(self):
        self.rml = MockRMLProcessor()
        self.scheduled_jobs = {} # {bundle_id: [section_ids]}

    # --- Event Consumers ---

    def consume_config_change(self, event: Dict):
        """
        Handles: system.config.changes
        Goal: Check for HOT sections and schedule proactive polling.
        """
        print(f"\n[Worker] Received CONFIG_CHANGE: {event['action']} for {event['bundle_id']}")
        
        hot_sections = event.get('hot_sections', [])
        if hot_sections:
            print(f"   -> Found {len(hot_sections)} HOT sections. Scheduling Polling Jobs...")
            # In a real system, this would register with Airflow/CeleryBeat
            self.scheduled_jobs[event['bundle_id']] = hot_sections
            print(f"   -> Scheduled polling for: {hot_sections}")
        else:
             print("   -> No HOT sections. Reactive hydration only.")

    def consume_refresh_request(self, event: Dict):
        """
        Handles: aom.refresh (Reactive MISS or Stale)
        Goal: Immediately hydrate the specific key.
        """
        print(f"\n[Worker] Received REFRESH_REQUEST: {event['rml']} for Cust='{event['cust']}'")
        self._hydrate_section(
            rml_uri=event['rml'],
            customer_id=event['cust'],
            redis_key=event['target_key'],
            ttl=event['ttl']
        )

    # --- Core Logic ---

    def _hydrate_section(self, rml_uri: str, customer_id: str, redis_key: str, ttl: int):
        # 1. Execute RML (SQL -> JSON)
        payload = self.rml.execute(rml_uri, customer_id)
        
        # 2. Envelope the Data
        envelope = {
            "section_id": "unknown", # simplified
            "freshness": "fresh",
            "generated_at": datetime.datetime.now().isoformat(),
            "data": payload
        }
        
        # 3. Write to Redis
        MockRedisCluster.write(redis_key, envelope, ttl)
        print(f"   [Worker] Hydration Complete. Data available in Redis.")

    # --- Simulation of Scheduler ---
    
    def run_scheduler_tick(self, customer_ids: List[str]):
        """Simulates one tick of the proactive poller."""
        print(f"\n[Scheduler] Tick... Checking jobs...")
        if not self.scheduled_jobs:
            print("   -> No jobs.")
            return

        for bundle, sections in self.scheduled_jobs.items():
            print(f"   -> Executing Polling for Bundle '{bundle}'...")
            for s_id in sections:
                # In real life, we'd query "Active Customers" for this bundle
                for cid in customer_ids:
                    # Construct mock RML/Key (In real life, derived from Graph)
                    # Simplified for mock:
                    rml = "rml:zelle_limits_sql" 
                    key = f"cust:{cid}:mem:{bundle}:limits:v1"
                    
                    self._hydrate_section(rml, cid, key, 300)

# ==============================================================================
# 3. Standalone Test
# ==============================================================================

if __name__ == "__main__":
    worker = OperationalWorker()
    
    # Test 1: Config Change
    worker.consume_config_change({
        "action": "DEPLOY_BUNDLE",
        "bundle_id": "chasepay:zelle",
        "hot_sections": ["chasepay:zelle:limits"]
    })
    
    # Test 2: Scheduler Tick (Proactive)
    worker.run_scheduler_tick(customer_ids=["12345"])
    
    # Test 3: Manual Refresh (Reactive)
    worker.consume_refresh_request({
        "rml": "rml:billpay_payees_sql",
        "cust": "99999",
        "target_key": "cust:99999:mem:bp:payees",
        "ttl": 3600
    })
