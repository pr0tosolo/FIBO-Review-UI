from datetime import datetime, date
from typing import Optional, List, Union
from pydantic import BaseModel, Field
from transaction_model import IndividualTransaction, Merchant
from credit_card_model import MonetaryAmount

class ZelleIdentifier(BaseModel):
    """
    Represents a Zelle alias (email or mobile number).
    """
    email: Optional[str] = Field(None, pattern=r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
    mobile_number: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{1,14}$")
    
    @property
    def alias(self) -> str:
        return self.email or self.mobile_number

class ZelleParty(BaseModel):
    """
    FIBO: fibo-fnd-pty-pty:PartyInRole
    """
    name: str
    zelle_id: ZelleIdentifier

class ZellePayee(ZelleParty):
    """
    FIBO: fibo-fnd-pas-ps:Payee
    """
    pass

class ZellePayer(ZelleParty):
    """
    FIBO: fibo-fnd-pas-ps:Payer
    """
    pass

class ZellePayment(IndividualTransaction):
    """
    FIBO: fibo-fbc-pas-caa:IndividualTransaction
    Extended with Zelle-specific fields.
    """
    zelle_payer: ZellePayer
    zelle_payee: ZellePayee
    is_instant: bool = Field(True, description="Whether the payment is processed instantly.")
    memo: Optional[str] = Field(None, description="Optional note for the payment.")
    service_provider: str = Field("Zelle", description="The service used for the transfer.")

class ZelleService(BaseModel):
    """
    FIBO: fibo-fbc-fct-fse:ElectronicFundsTransferService
    """
    name: str = "Zelle"
    description: Optional[str] = "Instant electronic funds transfer service."
