from datetime import datetime
from typing import Optional, Union, List, Any
from pydantic import BaseModel, Field

# Based on FIBO: FND/Arrangements/Arrangements.ttl (Selection/Arrangement)
# and TigerGraph GSQL DDL

class PreferenceValue(BaseModel):
    """
    Typed values for a preference.
    """
    value_id: str
    value_string: Optional[str] = None
    value_bool: Optional[bool] = None
    value_int: Optional[int] = None
    value_double: Optional[float] = None
    value_json: Optional[str] = Field(None, description="JSON string for complex values")
    last_updated_ts: datetime

class Preference(BaseModel):
    """
    Individual preference definition.
    FIBO: Aligned with skos:Concept or cmns-av:SelectionCriteria (loosely)
    """
    pref_id: str
    pref_key: str = Field(..., description="e.g., 'marketing_opt_in', 'statement_delivery'")
    pref_type: str = Field(..., description="e.g., 'Consent', 'Channel', 'Format'")
    description: Optional[str] = None
    created_ts: datetime
    updated_ts: datetime
    # Edges
    values: List[PreferenceValue] = []

class PreferenceSet(BaseModel):
    """
    A versioned collection of preferences for a party or account.
    FIBO: Aligned with fibo-fnd-arr-arr:Arrangement
    """
    prefset_id: str
    scope: str = Field(..., description="e.g., 'Retail', 'LOB:XYZ', 'Global'")
    jurisdiction: Optional[str] = Field(None, description="e.g., 'US-NY'")
    effective_from: datetime
    effective_to: Optional[datetime] = None
    version: int
    source_system: str
    created_ts: datetime
    updated_ts: datetime
    # Edges
    preferences: List[Preference] = []

class Channel(BaseModel):
    """
    Communication channel.
    """
    channel_id: str
    name: str
    description: Optional[str] = None

# Example of Preference applying to a Channel (Edge in DDL)
class ChannelPreference(Preference):
    applies_to_channels: List[Channel] = []
