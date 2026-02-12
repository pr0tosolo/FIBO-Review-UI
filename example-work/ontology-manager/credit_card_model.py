from enum import Enum
from typing import Optional, List
from datetime import date, datetime
from pydantic import BaseModel, Field, condecimal, constr
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from transaction_model import TransactionRecord

# Based on FIBO: LOAN/LoansSpecific/CardAccounts.ttl
# and TigerGraph GSQL DDL: Party, Person, Account

class CreditCardNetwork(str, Enum):
    """
    Classifiers for the network that processes transactions.
    FIBO: fibo-loan-spc-crd:CreditCardNetwork
    """
    VISA = "Visa"
    MASTERCARD = "Mastercard"
    AMERICAN_EXPRESS = "American Express"
    DISCOVER = "Discover"
    JCB = "JCB"

class Currency(str, Enum):
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"
    JPY = "JPY"
    # ... extensible

class MonetaryAmount(BaseModel):
    currency: Currency
    amount: condecimal(decimal_places=2)

class FeeStructure(BaseModel):
    """
    Extensible fee structure for cards.
    Can represent fixed fees, percentage-based fees, or 'greater of' combinations.
    """
    fixed_amount: Optional[MonetaryAmount] = None
    percentage: Optional[float] = Field(None, description="Percentage as decimal (e.g., 0.03 for 3%)")
    min_amount: Optional[MonetaryAmount] = None
    description: Optional[str] = None

class CreditCardProduct(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:CreditCardProduct
    """
    product_name: str
    network: CreditCardNetwork
    annual_fee: Optional[MonetaryAmount] = None
    balance_transfer_fee: Optional[FeeStructure] = None
    cash_advance_fee: Optional[FeeStructure] = None
    foreign_transaction_fee: Optional[FeeStructure] = None
    late_payment_fee: Optional[FeeStructure] = None
    is_metal: bool = False

class CardVerificationCode(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:CardVerificationCodeValue
    """
    code: str = Field(..., description="CVV, CVC, CID, or CSC")
    type: str = Field(..., description="Type of code (e.g., CVV2, CVC2, CID)")

class PrimaryAccountNumber(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:PrimaryCardAccountNumber
    """
    value: constr(min_length=13, max_length=19, pattern=r'^\d+$') = Field(..., description="The PAN number")
    
class PaymentCard(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:PaymentCard
    """
    pan: PrimaryAccountNumber
    expiration_date: date
    verification_code: Optional[CardVerificationCode] = None
    cardholder_name: str
    is_smart_card: bool = Field(False, description="Has integrated circuit (chip)")

class CreditCard(PaymentCard):
    """
    FIBO: fibo-loan-spc-crd:CreditCard
    """
    network: CreditCardNetwork

class Cardholder(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:Cardholder
    """
    party_id: str
    name: str
    tax_id: Optional[str] = None
    address: Optional[str] = None
    fibo_uri: Optional[str] = None
    party_type: str = "Person"
    status: str = "Active"
    created_ts: Optional[datetime] = None
    updated_ts: Optional[datetime] = None

class IssuingFinancialInstitution(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:IssuingFinancialInstitution
    """
    name: str
    lei_code: Optional[str] = None

class CreditCardAgreement(BaseModel):
    """
    FIBO: fibo-loan-spc-crd:CreditCardAgreement
    """
    borrower: Cardholder
    lender: IssuingFinancialInstitution
    terms_url: Optional[str] = None
    interest_rate_apr: float
    is_commercial: bool = Field(False, description="Distinction between consumer and commercial agreements")

class Account(BaseModel):
    """
    Base Account model aligned with DDL.
    """
    account_id: str = Field(..., primary_key=True)
    fibo_uri: Optional[str] = None
    account_type: str = Field(..., description="e.g., 'Deposit', 'CreditCard', 'Loan'")
    product_code: Optional[str] = None
    status: str = Field(..., description="e.g., 'Open', 'Closed', 'Frozen'")
    open_ts: datetime
    close_ts: Optional[datetime] = None
    updated_ts: datetime

class CreditCardAccount(Account):
    """
    FIBO: fibo-loan-spc-crd:CreditCardAccount
    """
    agreement: CreditCardAgreement
    cards: List[CreditCard] = []
    credit_limit: MonetaryAmount
    current_balance: MonetaryAmount
    available_credit: MonetaryAmount
    transaction_record: Optional["TransactionRecord"] = None

# Example Usage
if __name__ == "__main__":
    # Create an example structure
    agreement = CreditCardAgreement(
        borrower=Cardholder(name="John Doe"),
        lender=IssuingFinancialInstitution(name="Bank of Ontology"),
        interest_rate_apr=19.99,
        is_commercial=False
    )
    
    account = CreditCardAccount(
        account_id="ACC-123456789",
        agreement=agreement,
        credit_limit=MonetaryAmount(currency=Currency.USD, amount=10000.00),
        current_balance=MonetaryAmount(currency=Currency.USD, amount=450.50),
        available_credit=MonetaryAmount(currency=Currency.USD, amount=9549.50)
    )
    
    my_card = CreditCard(
        pan=PrimaryAccountNumber(value="4111111111111111"),
        expiration_date=date(2028, 12, 31),
        verification_code=CardVerificationCode(code="123", type="CVV2"),
        cardholder_name="John Doe",
        network=CreditCardNetwork.VISA,
        is_smart_card=True
    )
    
    account.cards.append(my_card)
    
    print(account.model_dump_json(indent=2))
