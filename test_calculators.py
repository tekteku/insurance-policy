import sys
import os
import tempfile
import pytest
from decimal import Decimal

# This line ensures the tests can find your main file
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Import the classes we want to test from your main file
from insurance_cli import PremiumCalculator, PolicyType, Database, Customer, Policy, Claim, ClaimStatus


# ---------------------------------------------------------
# TEST 1: The "Anti-Float" Finance Test
# ---------------------------------------------------------
def test_premium_is_always_decimal():
    premium = PremiumCalculator.calculate_annual_premium(
        Decimal("25000"), PolicyType.HOME, 40
    )
    assert isinstance(premium, Decimal), "CRITICAL: Premium must be Decimal, never float!"
    assert premium.as_tuple().exponent == -2, "Must have exactly 2 decimal places"


# ---------------------------------------------------------
# TEST 2: Business Logic Test (Age Loading)
# ---------------------------------------------------------
def test_young_driver_pays_more():
    young_premium = PremiumCalculator.calculate_annual_premium(
        Decimal("20000"), PolicyType.AUTO, 22  # 22 years old
    )
    senior_premium = PremiumCalculator.calculate_annual_premium(
        Decimal("20000"), PolicyType.AUTO, 40  # 40 years old
    )
    assert young_premium > senior_premium, "Business Rule Failed: Young drivers should pay a 30% surcharge"


# ---------------------------------------------------------
# TEST 3: Security Test (SQL Injection Prevention)
# ---------------------------------------------------------
def test_database_no_sql_injection():
    # Create a temporary database just for this test
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = Database(f.name)

        # A hacker tries to delete our tables via the first_name field
        hacker_name = "Robert'); DROP TABLE customers; --"
        evil_customer = Customer(None, hacker_name, "Tables", "hacker@test.com", 30, "Tunis")

        cid = db.create_customer(evil_customer)
        retrieved = db.get_customer(cid)

        # If parameterized queries (?) work, the database is NOT dropped.
        # It just saves the weird name as a normal string.
        assert retrieved["first_name"] == hacker_name, "SQL Injection vulnerability detected!"


# ---------------------------------------------------------
# TEST 4: The Core KPI Test (Loss Ratio)
# ---------------------------------------------------------
def test_loss_ratio_calculation():
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = Database(f.name)
        # 1. Create Customer
        cid = db.create_customer(Customer(None, "Test", "User", "test@t.com", 30, "Paris"))

        # 2. Create Policy (Premium = 1000)
        pid = db.create_policy(Policy(
            None, cid, PolicyType.AUTO, Decimal("20000"), Decimal("1000.00"),
            Decimal("500"), "2026-01-01", "2026-12-31"
        ))

        # 3. Submit and Approve a Claim (Amount = 400)
        clm_id = db.submit_claim(Claim(None, pid, Decimal("400.00"), "2026-02-01", "Scratch"))
        db.update_claim_status(clm_id, ClaimStatus.APPROVED, Decimal("400.00"))

        # 4. Check Loss Ratio (400 / 1000 = 40%)
        result = db.get_loss_ratio(pid)
        assert result["loss_ratio_percent"] == "40.00"
        assert "PROFITABLE" in result["status"]