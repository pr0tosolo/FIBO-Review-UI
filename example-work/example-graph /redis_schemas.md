# Redis Data Structures for Agent Operating Memory (AOM)

This document defines the JSON schemas for the Redis keys used in the Agent Operating Memory.

## 1. Key Naming Convention

-   **Manifest**: `mem:cust:{customer_id}:{agent}:v{schema_version}`
    -   *Recommended for Scale*: Use `{...}` hash tags if clustering: `mem:cust:{12345}:...`
-   **Section**: `cust:{customer_id}:mem{Product_context}:{feature_context}:{section_name}:v{schema_version}`
    -   *Recommended for Scale*: `cust:{12345}:mem:...` to ensure all sections for a customer reside on the same shard for efficient `MGET` operations.

## 2. Manifest Schema

The manifest is a lightweight index of all available memory sections for a customer.

```json
{
  "customer_id": "string",
  "generated_at": "ISO8601 Timestamp",
  "contexts": {
    "{context_name}": {
      "sections": {
        "{section_name}": {
          "redis_key": "string",
          "ttl_seconds": "integer",
          "max_stale_seconds": "integer",
          "priority": "integer",
          "required_for_actions": ["string"]
        }
      }
    }
  }
}
```

### Example

```json
{
  "customer_id": "12345",
  "generated_at": "2024-10-27T10:00:00Z",
  "contexts": {
    "zelle": {
      "sections": {
        "limits": {
          "redis_key": "cust:12345:mem:payments:zelle:limits:v1",
          "ttl_seconds": 900,
          "max_stale_seconds": 60,
          "priority": 10,
          "required_for_actions": ["send_zelle"]
        },
        "recipients": {
          "redis_key": "cust:12345:mem:payments:zelle:recipients:v1",
          "ttl_seconds": 86400,
          "max_stale_seconds": 3600,
          "priority": 50,
          "required_for_actions": ["send_zelle"]
        }
      }
    }
  }
}
```

## 3. Memory Section Schema (The Envelope)

Every memory section is wrapped in a standard envelope to manage versioning, staleness, and provenance.

```json
{
  "section_id": "string",
  "schema_version": "string",
  "etag": "string",
  "generated_at": "ISO8601 Timestamp",
  "expires_at": "ISO8601 Timestamp",
  "source": {
    "system": "string",
    "sla_ms": "integer",
    "latency_class": "string" // "hot", "warm", "cold"
  },
  "data": {
    // Feature-specific payload
  }
}
```

### Example: Zelle Limits (Hot Section)

```json
{
  "section_id": "zelle:limits",
  "schema_version": "1.0",
  "etag": "sha256:...",
  "generated_at": "2024-10-27T10:05:00Z",
  "expires_at": "2024-10-27T10:20:00Z",
  "source": {
    "system": "zelle_api",
    "sla_ms": 200,
    "latency_class": "hot"
  },
  "data": {
    "daily_limit": 5000.00,
    "remaining_limit": 4500.00,
    "min_transaction": 1.00
  }
}
```

### Example: Bill Pay Payees (Warm Section)

```json
{
  "section_id": "billpay:payees_due",
  "schema_version": "1.0",
  "etag": "sha256:...",
  "generated_at": "2024-10-27T08:00:00Z",
  "expires_at": "2024-10-27T12:00:00Z",
  "source": {
    "system": "billpay_system",
    "sla_ms": 1500,
    "latency_class": "warm"
  },
  "data": {
    "payees": [
      {
        "id": "p1",
        "name": "Electric Co",
        "amount_due": 120.50,
        "due_date": "2024-11-01"
      }
    ]
  }
}
```
