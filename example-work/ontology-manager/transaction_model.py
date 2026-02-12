from datetime import datetime, date
from typing import Optional, List
from pydantic import BaseModel, Field
from credit_card_model import MonetaryAmount, Currency

# Based on FIBO: FBC/ProductsAndServices/ClientsAndAccounts.ttl
# and BE/FunctionalEntities/FunctionalEntities.ttl

class Merchant(BaseModel):
    """
    FIBO: fibo-be-fct-fct:Merchant
    """
    name: str
    merchant_id: Optional[str] = None
    category_code: Optional[str] = Field(None, description="MCC (e.g., 5411 for Grocery Stores)")
    address: Optional[str] = None

class TransactionCategory(BaseModel):
    """
    FIBO: fibo-fbc-pas-caa:TransactionCategory
    """
    tag: str = Field(..., description="e.g., credit, debit, fee")
    description: Optional[str] = None

class IndividualTransaction(BaseModel):
    """
    FIBO: fibo-fbc-pas-caa:IndividualTransaction
    """
    transaction_id: str = Field(..., description="FIBO: fibo-fbc-pas-caa:TransactionIdentifier")
    merchant: Optional[Merchant] = None
    category: Optional[TransactionCategory] = None
    transaction_date: date = Field(..., description="FIBO: fibo-fbc-pas-caa:TransactionDate")
    posting_date: Optional[date] = Field(None, description="FIBO: fibo-fbc-pas-caa:PostingDate")
    amount: MonetaryAmount = Field(..., description="FIBO: fibo-fnd-acc-cur:hasMonetaryAmount")
    description: Optional[str] = Field(None, description="FIBO: fibo-fbc-pas-caa:hasTransactionDescription")
    status: str = Field("Posted", description="e.g., Pending, Posted, Canceled")

class TransactionRecord(BaseModel):
    """
    FIBO: fibo-fbc-pas-caa:TransactionRecord
    """
    record_id: str
    transactions: List[IndividualTransaction] = []
    account_id: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
