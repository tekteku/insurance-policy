import sys
import os
import tempfile
import pytest
from decimal import Decimal

# Ajoute le dossier parent au chemin pour trouver insurance_cli.py
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from insurance_cli import PremiumCalculator, PolicyType, Database, Customer, Policy, Claim, ClaimStatus

def test_premium_is_always_decimal():
    premium = PremiumCalculator.calculate_annual_premium(Decimal("25000"), PolicyType.HOME, 40)
    assert isinstance(premium, Decimal)
    assert premium.as_tuple().exponent == -2

def test_young_driver_pays_more():
    young_premium = PremiumCalculator.calculate_annual_premium(Decimal("20000"), PolicyType.AUTO, 22)
    senior_premium = PremiumCalculator.calculate_annual_premium(Decimal("20000"), PolicyType.AUTO, 40)
    assert young_premium > senior_premium

def test_database_no_sql_injection():
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = Database(f.name)
        hacker_name = "Robert'); DROP TABLE customers; --"
        evil_customer = Customer(None, hacker_name, "Tables", "hacker@test.com", 30, "Tunis")
        cid = db.create_customer(evil_customer)
        retrieved = db.get_customer(cid)
        assert retrieved["first_name"] == hacker_name

def test_loss_ratio_calculation():
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = Database(f.name)
        cid = db.create_customer(Customer(None, "Test", "User", "test@t.com", 30, "Paris"))
        pid = db.create_policy(Policy(None, cid, PolicyType.AUTO, Decimal("20000"), Decimal("1000.00"), Decimal("500"), "2026-01-01", "2026-12-31"))
        clm_id = db.submit_claim(Claim(None, pid, Decimal("400.00"), "2026-02-01", "Scratch"))
        db.update_claim_status(clm_id, ClaimStatus.APPROVED, Decimal("400.00"))
        result = db.get_loss_ratio(pid)
        assert result["loss_ratio_percent"] == "40.00"
        assert "PROFITABLE" in result["status"]
