from datetime import date
from zelle_model import ZellePayment, ZellePayer, ZellePayee, ZelleIdentifier, ZelleService
from credit_card_model import MonetaryAmount, Currency

def verify_zelle():
    # 1. Setup Payer and Payee
    payer = ZellePayer(
        name="Alice Smith",
        zelle_id=ZelleIdentifier(email="alice@example.com")
    )
    
    payee = ZellePayee(
        name="Bob Jones",
        zelle_id=ZelleIdentifier(mobile_number="+15550199")
    )
    
    # 2. Create an Instant Zelle Payment
    payment = ZellePayment(
        transaction_id="ZEL-001",
        zelle_payer=payer,
        zelle_payee=payee,
        transaction_date=date(2026, 2, 10),
        amount=MonetaryAmount(currency=Currency.USD, amount=75.00),
        description="Dinner split",
        is_instant=True,
        memo="Thanks for the pizza!"
    )
    
    print(f"Zelle Payment Created: {payment.transaction_id}")
    print(f"From: {payment.zelle_payer.name} ({payment.zelle_payer.zelle_id.alias})")
    print(f"To: {payment.zelle_payee.name} ({payment.zelle_payee.zelle_id.alias})")
    print(f"Amount: ${payment.amount.amount} {payment.amount.currency.name}")
    print(f"Status: {'Instant' if payment.is_instant else 'Scheduled'}")
    print(f"Memo: {payment.memo}")
    
    # Validation assertions
    assert payment.zelle_payer.zelle_id.email == "alice@example.com"
    assert payment.zelle_payee.zelle_id.mobile_number == "+15550199"
    assert payment.amount.amount == 75.00
    assert payment.is_instant is True
    
    # 3. Verify Zelle Service
    service = ZelleService()
    print(f"\nService: {service.name} - {service.description}")
    assert service.name == "Zelle"
    
    print("\nVerification successful! Zelle Bill Pay ontology models are working as expected.")

if __name__ == "__main__":
    verify_zelle()
