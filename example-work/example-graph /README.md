# Semantic Engine & Agent Memory Walkthrough

This document demonstrates the completed operational architecture for the Semantic Engine.

## 1. Architecture Overview (Scalable & Simpler)

-   **Topology (TigerGraph)**: Stores **Metadata & Definitions ONLY**.
    -   Small, cacheable, and extremely fast to query.
    -   Maps *Intents* -> *Contexts* -> *Templates*.
-   **State (Redis)**: Stores **Customer Data Instances**.
    -   **Scalable**: Uses Hash Tags (e.g., `cust:{12345}:...`) to ensure data locality on Redis Cluster shards.
    -   **Durable**: Persisted via RDB/AOF if needed, but primarily a cache of the System of Record.
-   **Worker (RML)**:
    -   **Instruction-Driven**: Reads `rml_mapping_uri` from the Graph.
    -   **Efficient**: Executes parameterized queries (e.g., `WHERE customer_id = ?`) to fetch single records efficiently.

## 2. The Journey

### Phase 1: Configuration (The Architect)
*Developer defines the memory shape using the SDK.*

1.  **Discovery**: "Find all features related to `Zelle`."
2.  **Mapping**: "Link `Zelle Limits` to `rml:zelle_limits_sql`."
3.  **Deployment**: SDK generates GSQL UPSERTs to definitions.
    *   **Result**: Graph now knows `Payment` needs `Zelle Limits`.
    *   **Event**: SDK publishes `CONFIG_CHANGE` event.

### Phase 2: Operation (The Systems)
*Worker ensures data availability based on the definitions.*

1.  **Proactive (Hot Data)**: 
    *   Worker receives `CONFIG_CHANGE`.
    *   Schedules job: "Every 60s, fetch `zelle:limits` for active users."
    *   Executes RML (SQL -> Redis).
2.  **Reactive (Cold Data)**:
    *   Worker waits for `REFRESH_REQUEST` (MISS) from Runtime.

### Phase 3: Runtime (The Agent)
*User asks: "Can I Zelle $50?"*

1.  **Semantic Search**: Intent -> `pay:ZellePayment`.
2.  **Graph Resolution**: Graph provides templates: 
    *   `cust:{id}:mem:zelle:limits:v1` (Hot)
    *   `cust:{id}:mem:zelle:recipients:v1` (Cold)
3.  **Hydration**:
    *   **Limits (Hot)**: HIT (Already in Redis via Proactive Worker). -> FAST (<1ms)
    *   **Recipients (Cold)**: MISS (Trigger Reactive Worker). -> WAIT (~100ms)
4.  **Composition**: Agent receives unified JSON.

### Phase 4: Login / Session Init (The Full Package)
*Agent starts a session and requests ALL context.*

1.  **API Call**: Agent/Orchestrator calls `POST /api/v1/sessions/init` with `{agent_id, customer_id}`.
2.  **Service**: Wrapper calls `HydrationService.hydrate_session()`.
3.  **One-Call Resolution**: Service executes **Redis Lua Script**:
    *   Fetches Manifest from `sys:agent:{id}:manifest` (Redis).
    *   **Generates Data Keys**: Interpolates runtime `12345` into templates (e.g., `cust:{...}:limits` -> `cust:12345:limits`).
    *   `MGETs` all Hot Data (Redis).
4.  **Result**: Agent receives fully populated JSON in **1 Network Round Trip**.

## 3. The Final Agent Memory

```json
{
  "agent_id": "payment",
  "customer_id": "12345",
  "intent": "payment:ZellePayment",
  "memory_context": {
    "zelle": {
      "limits": {
        "status": "fresh",
        "data": { "daily": 5000.00, "remaining": 4500.00 }
      },
      "recipients": {
        "status": "fresh",
        "data": [ { "name": "Mom", "id": "p1" } ]
      }
    }
  }
}
```

## 4. Key Artifacts

| Component | File | Description |
| :--- | :--- | :--- |
| **SDK** | `agent_memory_sdk.py` | Configures Bundles, publishes config events. |
| **Worker** | `operational_worker.py` | Consumes events, executes RML, maintains Redis. |
| **Runtime** | `hydration_service_mock.py` | End-to-end hydration service (Search->Resolve->Hydrate). |
| **Schema** | `schema.gsql` | Metadata-only Graph Schema. |
| **Logic** | `hydration_logic.md` | Detailed Protocol & Architecture. |
