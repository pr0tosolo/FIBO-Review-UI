from credit_card_model import (
    IssuingFinancialInstitution, 
    CreditCardAgreement, 
    CreditCardProduct, 
    CreditCardNetwork, 
    Cardholder, 
    Currency,
    MonetaryAmount,
    CreditCardAccount,
    FeeStructure
)
from pydantic import Field
from typing import ClassVar

# Ontology References:
# fibo-fbc-fct-usind:JPMorganChaseBankNationalAssociation
# LEI: 7H6GLXDRUGQFU57RNE97

class ChaseBank(IssuingFinancialInstitution):
    """
    Representation of JPMorgan Chase Bank, N.A. as defined in FIBO USExampleIndividuals.
    """
    # Pre-filled with accurate data from ontology
    name: str = Field(default="JPMorgan Chase Bank, National Association", frozen=True)
    lei_code: str = Field(default="7H6GLXDRUGQFU57RNE97", frozen=True)
    fdic_certificate_number: str = Field(default="628", description="FDIC Cert Number for Chase")

class ChaseCardProduct(CreditCardProduct):
    """
    Base class for Chase Credit Card Products.
    """
    issuer_name: str = Field(default="JPMorgan Chase Bank, N.A.", frozen=True)
    
class ChaseSapphireReserve(ChaseCardProduct):
    """
    Specific product model for Chase Sapphire Reserve.
    """
    product_name: str = "Chase Sapphire Reserve"
    network: CreditCardNetwork = CreditCardNetwork.VISA
    annual_fee: MonetaryAmount = Field(default_factory=lambda: MonetaryAmount(currency=Currency.USD, amount=550.00))
    balance_transfer_fee: FeeStructure = Field(default_factory=lambda: FeeStructure(
        percentage=0.05, 
        min_amount=MonetaryAmount(currency=Currency.USD, amount=5.00),
        description="Either $5 or 5% of the amount of each transfer, whichever is greater."
    ))
    cash_advance_fee: FeeStructure = Field(default_factory=lambda: FeeStructure(
        percentage=0.05, 
        min_amount=MonetaryAmount(currency=Currency.USD, amount=10.00),
        description="Either $10 or 5% of the amount of each transaction, whichever is greater."
    ))
    foreign_transaction_fee: FeeStructure = Field(default_factory=lambda: FeeStructure(
        percentage=0.00,
        description="None"
    ))
    is_metal: bool = True

class ChaseFreedomUnlimited(ChaseCardProduct):
    """
    Specific product model for Chase Freedom Unlimited.
    """
    product_name: str = "Chase Freedom Unlimited"
    network: CreditCardNetwork = CreditCardNetwork.VISA
    annual_fee: MonetaryAmount = Field(default_factory=lambda: MonetaryAmount(currency=Currency.USD, amount=0.00))
    balance_transfer_fee: FeeStructure = Field(default_factory=lambda: FeeStructure(
        percentage=0.05, 
        min_amount=MonetaryAmount(currency=Currency.USD, amount=5.00),
        description="Introductory fee of $5 or 3% for the first 60 days, then 5% or $5."
    ))
    cash_advance_fee: FeeStructure = Field(default_factory=lambda: FeeStructure(
        percentage=0.05, 
        min_amount=MonetaryAmount(currency=Currency.USD, amount=10.00)
    ))
    foreign_transaction_fee: FeeStructure = Field(default_factory=lambda: FeeStructure(
        percentage=0.03,
        description="3% of each transaction in U.S. dollars"
    ))

# Example instance creator
def create_chase_account(cardholder: Cardholder, product: ChaseCardProduct) -> CreditCardAccount:
    """
    Factory function to create a Chase account for a specific product.
    """
    chase_bank = ChaseBank()
    
    # Create the agreement
    agreement = CreditCardAgreement(
        borrower=cardholder,
        lender=chase_bank,
        interest_rate_apr=20.24, # Example variable APR
        is_commercial=False,
        terms_url="https://www.chase.com/personal/credit-cards/cardmember-agreement"
    )
    
    # Return a mocked account
    return CreditCardAccount(
        account_id="CHASE-8888-9999",
        agreement=agreement,
        credit_limit=MonetaryAmount(currency=Currency.USD, amount=15000.00),
        current_balance=MonetaryAmount(currency=Currency.USD, amount=0.00),
        available_credit=MonetaryAmount(currency=Currency.USD, amount=15000.00)
    )

if __name__ == "__main__":
    # Example Usage
    customer = Cardholder(name="Alice Smith", address="123 Main St, New York, NY")
    product = ChaseSapphireReserve()
    
    account = create_chase_account(customer, product)
    print("--- Chase Product Details ---")
    print(product.model_dump_json(indent=2))
    print("\n--- Chase Account Details ---")
    print(account.model_dump_json(indent=2))
