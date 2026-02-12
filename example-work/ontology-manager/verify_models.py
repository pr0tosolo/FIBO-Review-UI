from datetime import datetime, date
from credit_card_model import (
    CreditCardAccount, CreditCardAgreement, Cardholder, 
    IssuingFinancialInstitution, MonetaryAmount, Currency,
    CreditCard, PrimaryAccountNumber, CardVerificationCode, CreditCardNetwork
)
from customer_preference_model import PreferenceSet, Preference, PreferenceValue
from agent_tool_model import Capability, Tool, Permission

def verify():
    # 1. Verify Preferences
    val = PreferenceValue(
        value_id="val-1",
        value_bool=True,
        last_updated_ts=datetime.now()
    )
    pref = Preference(
        pref_id="pref-1",
        pref_key="marketing_opt_in",
        pref_type="Consent",
        created_ts=datetime.now(),
        updated_ts=datetime.now(),
        values=[val]
    )
    pref_set = PreferenceSet(
        prefset_id="pset-1",
        scope="Global",
        version=1,
        source_system="CRM",
        effective_from=datetime.now(),
        created_ts=datetime.now(),
        updated_ts=datetime.now(),
        preferences=[pref]
    )
    print("PreferenceSet validated.")

    # 2. Verify Agent Tools
    perm = Permission(
        permission_id="perm-1",
        name="execute_payment",
        updated_ts=datetime.now()
    )
    tool = Tool(
        tool_id="tool-1",
        name="pay_bill",
        tool_version="1.0.0",
        runtime="lambda",
        updated_ts=datetime.now(),
        governed_by=[perm]
    )
    cap = Capability(
        capability_id="cap-1",
        name="Payment Processing",
        created_ts=datetime.now(),
        updated_ts=datetime.now(),
        implemented_by=[tool]
    )
    print("Capability validated.")

    # 3. Verify Account Extension
    agreement = CreditCardAgreement(
        borrower=Cardholder(party_id="P1", name="John Doe"),
        lender=IssuingFinancialInstitution(name="Bank of Ontology"),
        interest_rate_apr=19.99
    )
    acc = CreditCardAccount(
        account_id="ACC-1",
        account_type="CreditCard",
        status="Open",
        open_ts=datetime.now(),
        updated_ts=datetime.now(),
        agreement=agreement,
        credit_limit=MonetaryAmount(currency=Currency.USD, amount=5000),
        current_balance=MonetaryAmount(currency=Currency.USD, amount=0),
        available_credit=MonetaryAmount(currency=Currency.USD, amount=5000)
    )
    print("CreditCardAccount (Extended) validated.")

if __name__ == "__main__":
    verify()
