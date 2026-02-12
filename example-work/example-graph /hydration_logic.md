# Hydration Protocol & Semantic Search Logic

This document describes the logic for converting a user's intent into a fully hydrated, agent-ready memory object.

## Core Flow: "Search -> Resolve -> Hydrate"

### 1. Semantic Search
**Goal**: Identify the `ActionTemplate` or `Feature` relevant to the user's request.

*   **Input**: User query (e.g., "I need to pay my electric bill").
*   **Process**: Vector search against `TaxonomyTerm` and `ActionTemplate` descriptions.
*   **Result**: Identified Term URI: `chase-pay:BillPayInstruction`.

### 2. Graph Resolution (TigerGraph)
**Goal**: Find the necessary memory pointers (definitions) for the current intent.

*   **Query**: `get_memory_definitions(agent_id, intent_uri)`
    *   *Note: Customer ID is NOT passed to the graph query, as the graph is metadata-only.*
*   **Logic**:
    1.  Match `intent_uri` -> `ActionTemplate` (e.g., `schedule_bill_payment`).
    2.  Traverse `ACTION_REQUIRES_SECTION` -> `MemorySectionDefinition`.
    3.  Traverse `AgentDefinition` -> `FeatureContextDefinition`.
    4.  Intersect: Find the specific `MemorySectionDefinition` instances in this context.
*   **Result**: A list of **Key Templates** and Metadata:
    ```json
    [
      { 
        "template": "cust:{customer_id}:mem:payments:billpay:payees_due:v1", 
        "ttl": 3600, 
        "priority": 10 
      }
    ]
    ```

### 3. Runtime Key Generation
**Goal**: Instantiate the templates for the specific customer.

*   **Input**: `customer_id` (from API request) + Templates (from Graph).
*   **Process**: Interpolate `{customer_id}` into the template strings.
*   **Output**: Resolved Redis Keys:
    -   `cust:123:mem:payments:billpay:payees_due:v1`

### 4. Data Hydration (Redis)
**Goal**: Fetch the actual data payload.

*   **Logic**:
    1.  `MGET` all resolved Redis keys.
    2.  **Staleness Check**: For each section (e.g., `zelle:limits`), Compare `now` vs `expires_at`.
        *   **Fresh**: Return data immediately.
        *   **Stale/Missing**: Trigger **Async Refresh** via Worker.

### 5. Worker Execution (RML)
**Goal**: Hydrate the Redis key using the definition's instructions.

*   **Input**: `section_id`, `customer_id`, `rml_mapping_uri` (from Graph Definition).
*   **Process**:
    1.  Worker resolves `rml_mapping_uri` (e.g., `http://.../ZelleLimitsMapping`).
    2.  Executes the RML Processor:
        *   **Source**: Queries the SQL/API defined in the RML (interpolating `{customer_id}`).
        *   **Map**: Transforms the result into the JSON Envelope.
        *   **Target**: Writes the JSON to the Redis Key with the defined `TTL`.

### 6. Handling Latency & Freshness
**Goal**: Manage high-latency sources (>10ms) vs. low-latency agent requirements.

*   **The Problem**: If a source takes 500ms but the Agent needs data in 10ms.
*   **The Solution**: **Proactive vs. Reactive Hydration**.
    *   **Hot Sections (`latency_class: hot`)**:
        *   The Graph Metadata (`ttl_seconds`, `max_stale_seconds`) dictates the contract.
        *   If `ttl` is short (e.g., 60s), the Refresh Worker must be scheduled **proactively** (e.g., every 50s) or triggered by *Activity Events* (e.g., "User logged in"), ensuring Redis is always fresh.
        *   The Agent *reads from Redis* (<1ms), strictly adhering to `max_stale`.
    *   **Warm/Cold Sections**:
        *   Can be hydrated **Reactive** (on demand) if the agent tolerates the wait, or lazily if `stale_ok` is allowed.
    *   **Manifest Role**: The Agent checks the Manifest. If `freshness=stale` and `stale_ok=false`, the Agent *knows* it must block or request a refresh, explicitly handling the latency trade-off.
