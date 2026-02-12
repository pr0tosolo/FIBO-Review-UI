from datetime import date, timedelta
from transaction_model import IndividualTransaction, Merchant, TransactionCategory, TransactionRecord
from credit_card_model import MonetaryAmount, Currency

def verify_transactions():
    # 1. Setup sample data
    today = date(2026, 2, 6)
    last_week_start = today - timedelta(days=7)
    
    amazon = Merchant(name="Amazon", category_code="5942")
    starbucks = Merchant(name="Starbucks", category_code="5812")
    rent = Merchant(name="Apartment Corp", category_code="6513")
    
    shopping = TransactionCategory(tag="debit", description="Shopping")
    food = TransactionCategory(tag="debit", description="Dining")
    housing = TransactionCategory(tag="debit", description="Rent")
    
    t1 = IndividualTransaction(
        transaction_id="TX1",
        merchant=amazon,
        category=shopping,
        transaction_date=today - timedelta(days=2),
        amount=MonetaryAmount(currency=Currency.USD, amount=120.50),
        description="Books"
    )
    
    t2 = IndividualTransaction(
        transaction_id="TX2",
        merchant=starbucks,
        category=food,
        transaction_date=today - timedelta(days=3),
        amount=MonetaryAmount(currency=Currency.USD, amount=15.75),
        description="Coffee"
    )
    
    t3 = IndividualTransaction(
        transaction_id="TX3",
        merchant=rent,
        category=housing,
        transaction_date=today - timedelta(days=5),
        amount=MonetaryAmount(currency=Currency.USD, amount=2500.00),
        description="Monthly Rent"
    )
    
    t4 = IndividualTransaction( # Older than last week
        transaction_id="TX4",
        merchant=amazon,
        category=shopping,
        transaction_date=today - timedelta(days=10),
        amount=MonetaryAmount(currency=Currency.USD, amount=50.00),
        description="Late delivery"
    )
    
    record = TransactionRecord(
        record_id="REC-1",
        account_id="ACC-123",
        transactions=[t1, t2, t3, t4]
    )
    
    # 2. Query: "largest transactions on my credit card last week"
    last_week_txs = [t for t in record.transactions if t.transaction_date >= last_week_start]
    sorted_txs = sorted(last_week_txs, key=lambda x: x.amount.amount, reverse=True)
    
    print(f"Transactions from last week (since {last_week_start}):")
    for tx in sorted_txs:
        print(f"- {tx.transaction_date}: {tx.merchant.name} - ${tx.amount.amount} ({tx.description})")
    
    # Validation assertions
    assert len(last_week_txs) == 3
    assert sorted_txs[0].transaction_id == "TX3" # Rent is the largest
    print("\nVerification successful! Logic correctly identified largest transactions from last week.")

if __name__ == "__main__":
    verify_transactions()
