from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

# FIBO URI Alignments:
# Capability: https://spec.edmcouncil.org/fibo/vocabulary/FND/Law/LegalCapacity/ContractualCapability
# Permission: https://spec.edmcouncil.org/fibo/vocabulary/FND/Law/LegalCapacity/License

class Permission(BaseModel):
    """
    FIBO: fibo-fnd-law-lcap:License
    """
    permission_id: str
    name: str
    description: Optional[str] = None
    policy_json: Optional[str] = Field(None, description="ABAC/RBAC policy definition as JSON string")
    updated_ts: datetime

class Tool(BaseModel):
    """
    Represents a functional tool or API endpoint.
    """
    tool_id: str
    name: str = Field(..., description="Function name or endpoint name")
    description: Optional[str] = None
    input_schema_json: Optional[str] = Field(None, description="JSON Schema for inputs")
    output_schema_json: Optional[str] = Field(None, description="JSON Schema for outputs")
    tool_version: str
    runtime: str = Field(..., description="e.g., 'lambda', 'ecs', 'internal-api'")
    endpoint: Optional[str] = None
    updated_ts: datetime
    # Edges
    governed_by: List[Permission] = []

class Capability(BaseModel):
    """
    FIBO: fibo-fnd-law-lcap:ContractualCapability
    """
    capability_id: str
    name: str
    description: Optional[str] = None
    created_ts: datetime
    updated_ts: datetime
    # Edges
    implemented_by: List[Tool] = []
