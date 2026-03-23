#!/usr/bin/env python3
"""
============================================================
PROJECT 1: Insurance Policy Manager CLI
Stack: Python 3.10+ + SQLite (built-in, zero install)
GitHub: github.com/tekteku/insurance-policy-cli

What this shows recruiters:
- Python OOP (classes, inheritance, dataclasses)
- SQLite with parameterized queries (NO SQL injection)
- Decimal for financial precision (never float)
- Loss ratio (S/P ratio) calculation = core insurance KPI
- CLI design with argparse
- Input validation and error handling
============================================================

SETUP (2 minutes):
  mkdir insurance-policy-cli
  cd insurance-policy-cli
  python insurance_cli.py --help

NO DEPENDENCIES. Runs with Python 3.10+ standard library only.
"""

import sqlite3
import argparse
import sys
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional
from enum import Enum
import json


# ── Constants ─────────────────────────────────────────────────────────────────
DB_PATH = "insurance.db"
TWO_PLACES = Decimal("0.01")


# ── Enums ──────────────────────────────────────────────────────────────────────
class PolicyType(Enum):
    AUTO = "AUTO"
    HOME = "HOME"
    HEALTH = "HEALTH"
    LIFE = "LIFE"

class ClaimStatus(Enum):
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PAID = "PAID"


# ── Data classes ───────────────────────────────────────────────────────────────
@dataclass
class Customer:
    id: Optional[int]
    first_name: str
    last_name: str
    email: str
    age: int
    city: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


@dataclass
class Policy:
    id: Optional[int]
    customer_id: int
    policy_type: PolicyType
    coverage_amount: Decimal       # BigDecimal equivalent — always Decimal
    annual_premium: Decimal        # Never float for money
    deductible: Decimal
    start_date: str
    end_date: str
    active: bool = True

    def loss_ratio(self, total_claims: Decimal) -> Decimal:
        """
        Loss Ratio (S/P) = Total Claims Paid / Total Premiums Collected
        Core KPI in insurance. Target: < 60% for profitability.
        """
        if self.annual_premium == Decimal("0"):
            return Decimal("0")
        ratio = (total_claims / self.annual_premium) * 100
        return ratio.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class Claim:
    id: Optional[int]
    policy_id: int
    claimed_amount: Decimal
    incident_date: str
    description: str
    status: ClaimStatus = ClaimStatus.SUBMITTED
    approved_amount: Optional[Decimal] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


# ── Database Layer ─────────────────────────────────────────────────────────────
class Database:
    """SQLite database manager. All queries are parameterized."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_schema()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")  # Enable FK constraints
        return conn

    def _init_schema(self):
        """Create tables if they don't exist."""
        with self._get_connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS customers (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    first_name TEXT    NOT NULL,
                    last_name  TEXT    NOT NULL,
                    email      TEXT    NOT NULL UNIQUE,
                    age        INTEGER NOT NULL CHECK (age >= 18),
                    city       TEXT    NOT NULL,
                    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS policies (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id      INTEGER NOT NULL REFERENCES customers(id),
                    policy_type      TEXT    NOT NULL
                                     CHECK (policy_type IN ('AUTO','HOME','HEALTH','LIFE')),
                    coverage_amount  TEXT    NOT NULL,
                    annual_premium   TEXT    NOT NULL,
                    deductible       TEXT    NOT NULL,
                    start_date       TEXT    NOT NULL,
                    end_date         TEXT    NOT NULL,
                    active           INTEGER NOT NULL DEFAULT 1,
                    created_at       TEXT    NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS claims (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    policy_id        INTEGER NOT NULL REFERENCES policies(id),
                    claimed_amount   TEXT    NOT NULL,
                    approved_amount  TEXT,
                    incident_date    TEXT    NOT NULL,
                    description      TEXT    NOT NULL,
                    status           TEXT    NOT NULL DEFAULT 'SUBMITTED',
                    created_at       TEXT    NOT NULL DEFAULT (datetime('now'))
                );

                CREATE INDEX IF NOT EXISTS idx_policies_customer
                    ON policies(customer_id);
                CREATE INDEX IF NOT EXISTS idx_claims_policy
                    ON claims(policy_id);
            """)

    # ── Customer CRUD ────────────────────────────────────────────────────────
    def create_customer(self, c: Customer) -> int:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO customers (first_name, last_name, email, age, city)"
                " VALUES (?, ?, ?, ?, ?)",
                (c.first_name, c.last_name, c.email, c.age, c.city)
            )
            return cursor.lastrowid

    def get_customer(self, customer_id: int) -> Optional[dict]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM customers WHERE id = ?", (customer_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_customers(self) -> list[dict]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM customers ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    # ── Policy CRUD ──────────────────────────────────────────────────────────
    def create_policy(self, p: Policy) -> int:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO policies
                   (customer_id, policy_type, coverage_amount, annual_premium,
                    deductible, start_date, end_date, active)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (p.customer_id, p.policy_type.value,
                 str(p.coverage_amount), str(p.annual_premium),
                 str(p.deductible), p.start_date, p.end_date,
                 1 if p.active else 0)
            )
            return cursor.lastrowid

    def get_policy(self, policy_id: int) -> Optional[dict]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT p.*, c.first_name, c.last_name, c.email
                   FROM policies p
                   JOIN customers c ON p.customer_id = c.id
                   WHERE p.id = ?""",
                (policy_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_policies(self, customer_id: Optional[int] = None) -> list[dict]:
        with self._get_connection() as conn:
            if customer_id:
                rows = conn.execute(
                    """SELECT p.*, c.first_name || ' ' || c.last_name AS customer_name
                       FROM policies p JOIN customers c ON p.customer_id = c.id
                       WHERE p.customer_id = ? ORDER BY p.created_at DESC""",
                    (customer_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT p.*, c.first_name || ' ' || c.last_name AS customer_name
                       FROM policies p JOIN customers c ON p.customer_id = c.id
                       ORDER BY p.created_at DESC"""
                ).fetchall()
            return [dict(r) for r in rows]

    def deactivate_policy(self, policy_id: int):
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE policies SET active = 0 WHERE id = ?", (policy_id,)
            )

    # ── Claims CRUD ──────────────────────────────────────────────────────────
    def submit_claim(self, c: Claim) -> int:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO claims
                   (policy_id, claimed_amount, incident_date, description, status)
                   VALUES (?, ?, ?, ?, ?)""",
                (c.policy_id, str(c.claimed_amount),
                 c.incident_date, c.description, c.status.value)
            )
            return cursor.lastrowid

    def update_claim_status(self, claim_id: int, status: ClaimStatus,
                             approved_amount: Optional[Decimal] = None):
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE claims SET status = ?, approved_amount = ? WHERE id = ?",
                (status.value,
                 str(approved_amount) if approved_amount else None,
                 claim_id)
            )

    def list_claims(self, policy_id: int) -> list[dict]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM claims WHERE policy_id = ? ORDER BY created_at DESC",
                (policy_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ── Analytics ────────────────────────────────────────────────────────────
    def get_loss_ratio(self, policy_id: int) -> dict:
        """
        S/P Ratio: Sinistres / Primes (Claims / Premiums)
        The core profitability KPI in insurance.
        < 60% = profitable, > 100% = losing money
        """
        with self._get_connection() as conn:
            policy_row = conn.execute(
                "SELECT annual_premium FROM policies WHERE id = ?",
                (policy_id,)
            ).fetchone()
            if not policy_row:
                return {"error": "Policy not found"}

            claims_row = conn.execute(
                """SELECT SUM(CAST(approved_amount AS REAL)) AS total_approved
                   FROM claims
                   WHERE policy_id = ? AND status IN ('APPROVED', 'PAID')""",
                (policy_id,)
            ).fetchone()

            premium = Decimal(policy_row["annual_premium"])
            total_claims = Decimal(
                str(claims_row["total_approved"] or 0)
            )

            if premium == Decimal("0"):
                ratio = Decimal("0")
            else:
                ratio = (total_claims / premium * 100).quantize(
                    TWO_PLACES, rounding=ROUND_HALF_UP
                )

            return {
                "policy_id": policy_id,
                "annual_premium": str(premium),
                "total_claims_paid": str(total_claims),
                "loss_ratio_percent": str(ratio),
                "status": (
                    "PROFITABLE (< 60%)" if ratio < 60 else
                    "BREAK EVEN (60-100%)" if ratio <= 100 else
                    "LOSS-MAKING (> 100%)"
                )
            }

    def portfolio_summary(self) -> dict:
        """Portfolio-level KPIs."""
        with self._get_connection() as conn:
            row = conn.execute("""
                SELECT
                    (SELECT COUNT(*) FROM customers)                          AS total_customers,
                    (SELECT COUNT(*) FROM policies WHERE active = 1)          AS active_policies,
                    (SELECT COUNT(*) FROM claims WHERE status = 'SUBMITTED')  AS pending_claims,
                    (SELECT SUM(CAST(annual_premium AS REAL))
                     FROM policies WHERE active = 1)                          AS total_premiums,
                    (SELECT SUM(CAST(approved_amount AS REAL))
                     FROM claims WHERE status IN ('APPROVED','PAID'))         AS total_claims_paid
            """).fetchone()

            total_premiums  = Decimal(str(row["total_premiums"]  or 0))
            total_claims    = Decimal(str(row["total_claims_paid"] or 0))
            portfolio_ratio = (
                (total_claims / total_premiums * 100).quantize(TWO_PLACES)
                if total_premiums > 0 else Decimal("0")
            )

            return {
                "total_customers":    row["total_customers"],
                "active_policies":    row["active_policies"],
                "pending_claims":     row["pending_claims"],
                "total_premiums_eur": str(total_premiums),
                "total_claims_eur":   str(total_claims),
                "portfolio_sp_ratio": str(portfolio_ratio) + "%",
            }


# ── Premium Calculation ────────────────────────────────────────────────────────
class PremiumCalculator:
    """
    Calculate insurance premiums using Decimal arithmetic.
    Never float. Never double. Decimal only for money.
    """
    BASE_RATES = {
        PolicyType.AUTO:   Decimal("0.030"),
        PolicyType.HOME:   Decimal("0.008"),
        PolicyType.HEALTH: Decimal("0.045"),
        PolicyType.LIFE:   Decimal("0.020"),
    }

    @classmethod
    def calculate_annual_premium(
        cls,
        coverage: Decimal,
        policy_type: PolicyType,
        age: int
    ) -> Decimal:
        base_rate = cls.BASE_RATES[policy_type]
        raw_premium = coverage * base_rate

        # Age loading: young (<25) or senior (>65) pay more
        if age < 25:
            raw_premium = raw_premium * Decimal("1.30")
        elif age > 65:
            raw_premium = raw_premium * Decimal("1.20")

        return raw_premium.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


# ── Validation ─────────────────────────────────────────────────────────────────
def validate_decimal(value: str, field_name: str,
                     minimum: Decimal = Decimal("0")) -> Decimal:
    try:
        d = Decimal(value)
        if d < minimum:
            print(f"ERROR: {field_name} must be >= {minimum}")
            sys.exit(1)
        return d
    except InvalidOperation:
        print(f"ERROR: {field_name} must be a valid number, got: '{value}'")
        sys.exit(1)


def validate_date(value: str, field_name: str) -> str:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return value
    except ValueError:
        print(f"ERROR: {field_name} must be YYYY-MM-DD format, got: '{value}'")
        sys.exit(1)


# ── CLI Commands ───────────────────────────────────────────────────────────────
def cmd_customer_add(args, db: Database):
    customer = Customer(
        id=None,
        first_name=args.first_name,
        last_name=args.last_name,
        email=args.email,
        age=args.age,
        city=args.city
    )
    try:
        cid = db.create_customer(customer)
        print(f"✓ Customer created: ID={cid} | {customer.full_name} | {args.email}")
    except sqlite3.IntegrityError:
        print(f"ERROR: Email '{args.email}' already exists")
        sys.exit(1)


def cmd_customer_list(args, db: Database):
    customers = db.list_customers()
    if not customers:
        print("No customers found.")
        return
    print(f"\n{'ID':>4} {'Name':<25} {'Email':<30} {'Age':>4} {'City':<15}")
    print("─" * 80)
    for c in customers:
        print(f"{c['id']:>4} {c['first_name']+' '+c['last_name']:<25} "
              f"{c['email']:<30} {c['age']:>4} {c['city']:<15}")
    print(f"\nTotal: {len(customers)} customers")


def cmd_policy_create(args, db: Database):
    customer = db.get_customer(args.customer_id)
    if not customer:
        print(f"ERROR: Customer ID {args.customer_id} not found")
        sys.exit(1)

    coverage  = validate_decimal(args.coverage, "coverage_amount", Decimal("1000"))
    deduct    = validate_decimal(args.deductible, "deductible", Decimal("0"))
    start_dt  = validate_date(args.start_date, "start_date")
    end_dt    = validate_date(args.end_date, "end_date")
    ptype     = PolicyType[args.type.upper()]

    # Auto-calculate premium if not provided
    if args.premium:
        premium = validate_decimal(args.premium, "annual_premium", Decimal("0.01"))
    else:
        premium = PremiumCalculator.calculate_annual_premium(
            coverage, ptype, customer["age"]
        )
        print(f"  Auto-calculated premium: EUR {premium}/year")

    policy = Policy(
        id=None,
        customer_id=args.customer_id,
        policy_type=ptype,
        coverage_amount=coverage,
        annual_premium=premium,
        deductible=deduct,
        start_date=start_dt,
        end_date=end_dt
    )
    pid = db.create_policy(policy)
    print(f"✓ Policy created: ID={pid} | {ptype.value} | "
          f"Coverage=EUR {coverage} | Premium=EUR {premium}/year")


def cmd_policy_list(args, db: Database):
    policies = db.list_policies(
        customer_id=args.customer_id if hasattr(args, 'customer_id') else None
    )
    if not policies:
        print("No policies found.")
        return
    print(f"\n{'ID':>4} {'Customer':<22} {'Type':<8} {'Coverage':>14} "
          f"{'Premium':>12} {'Active':<8}")
    print("─" * 75)
    for p in policies:
        active = "✓ Active" if p['active'] else "✗ Inactive"
        print(f"{p['id']:>4} {p['customer_name']:<22} {p['policy_type']:<8} "
              f"EUR {Decimal(p['coverage_amount']):>11,.2f} "
              f"EUR {Decimal(p['annual_premium']):>9,.2f} "
              f"{active:<8}")


def cmd_claim_submit(args, db: Database):
    policy = db.get_policy(args.policy_id)
    if not policy:
        print(f"ERROR: Policy ID {args.policy_id} not found")
        sys.exit(1)

    amount    = validate_decimal(args.amount, "claimed_amount", Decimal("1"))
    date_str  = validate_date(args.date, "incident_date")

    # Validate: claim cannot exceed coverage
    coverage = Decimal(policy["coverage_amount"])
    if amount > coverage:
        print(f"ERROR: Claim amount EUR {amount} exceeds "
              f"coverage EUR {coverage}")
        sys.exit(1)

    claim = Claim(
        id=None,
        policy_id=args.policy_id,
        claimed_amount=amount,
        incident_date=date_str,
        description=args.description
    )
    cid = db.submit_claim(claim)
    print(f"✓ Claim submitted: ID={cid} | Policy {args.policy_id} | "
          f"EUR {amount} | Date: {date_str}")


def cmd_claim_approve(args, db: Database):
    amount = validate_decimal(args.amount, "approved_amount", Decimal("0"))
    db.update_claim_status(args.claim_id, ClaimStatus.APPROVED, amount)
    print(f"✓ Claim {args.claim_id} APPROVED | EUR {amount}")


def cmd_claim_reject(args, db: Database):
    db.update_claim_status(args.claim_id, ClaimStatus.REJECTED)
    print(f"✓ Claim {args.claim_id} REJECTED")


def cmd_loss_ratio(args, db: Database):
    result = db.get_loss_ratio(args.policy_id)
    if "error" in result:
        print(f"ERROR: {result['error']}")
        sys.exit(1)
    print(f"\n{'─'*45}")
    print(f"  S/P Loss Ratio — Policy ID {result['policy_id']}")
    print(f"{'─'*45}")
    print(f"  Annual Premium    : EUR {result['annual_premium']}")
    print(f"  Total Claims Paid : EUR {result['total_claims_paid']}")
    print(f"  S/P Ratio         : {result['loss_ratio_percent']}%")
    print(f"  Status            : {result['status']}")
    print(f"{'─'*45}")


def cmd_portfolio(args, db: Database):
    s = db.portfolio_summary()
    print(f"\n{'═'*45}")
    print(f"  PORTFOLIO SUMMARY")
    print(f"{'═'*45}")
    print(f"  Total Customers   : {s['total_customers']}")
    print(f"  Active Policies   : {s['active_policies']}")
    print(f"  Pending Claims    : {s['pending_claims']}")
    print(f"  Total Premiums    : EUR {s['total_premiums_eur']}")
    print(f"  Total Claims Paid : EUR {s['total_claims_eur']}")
    print(f"  Portfolio S/P     : {s['portfolio_sp_ratio']}")
    print(f"{'═'*45}")


def cmd_seed(args, db: Database):
    """Insert demo data for testing."""
    print("Seeding demo data...")

    # Customers
    customers = [
        Customer(None, "Taher", "Chabaane", "taher@example.com", 27, "Luxembourg"),
        Customer(None, "Sophie", "Martin", "sophie@example.com", 35, "Bruxelles"),
        Customer(None, "Carlos", "Garcia", "carlos@example.com", 42, "Madrid"),
        Customer(None, "Ana", "Silva", "ana@example.com", 29, "Lisbonne"),
    ]
    ids = []
    for c in customers:
        try:
            ids.append(db.create_customer(c))
        except sqlite3.IntegrityError:
            pass  # Already seeded

    # Policies (only if customers were just created)
    if ids:
        policies = [
            Policy(None, ids[0], PolicyType.AUTO,
                   Decimal("25000"), Decimal("750.00"), Decimal("500"),
                   "2026-01-01", "2026-12-31"),
            Policy(None, ids[1], PolicyType.HOME,
                   Decimal("180000"), Decimal("1440.00"), Decimal("1000"),
                   "2026-01-01", "2026-12-31"),
            Policy(None, ids[2], PolicyType.AUTO,
                   Decimal("35000"), Decimal("1050.00"), Decimal("750"),
                   "2026-01-01", "2026-12-31"),
            Policy(None, ids[3], PolicyType.HEALTH,
                   Decimal("50000"), Decimal("2250.00"), Decimal("200"),
                   "2026-01-01", "2026-12-31"),
        ]
        policy_ids = [db.create_policy(p) for p in policies]

        # Claims
        claims_data = [
            Claim(None, policy_ids[0], Decimal("3500.00"),
                  "2026-02-15", "Rear-end collision at intersection"),
            Claim(None, policy_ids[1], Decimal("8200.00"),
                  "2026-03-10", "Water damage from burst pipe"),
        ]
        for claim in claims_data:
            cid = db.submit_claim(claim)
            db.update_claim_status(cid, ClaimStatus.APPROVED,
                                   claim.claimed_amount * Decimal("0.9"))

    print("✓ Demo data seeded. Run: python insurance_cli.py portfolio")


# ── Main CLI ───────────────────────────────────────────────────────────────────
def main():
    db = Database()

    parser = argparse.ArgumentParser(
        description="Insurance Policy Manager CLI — Finance/Assurance Portfolio Project",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python insurance_cli.py seed
  python insurance_cli.py customer add --first-name Taher --last-name Chabaane \\
      --email taher@example.com --age 27 --city Luxembourg
  python insurance_cli.py customer list
  python insurance_cli.py policy create --customer-id 1 --type AUTO \\
      --coverage 25000 --deductible 500 --start 2026-01-01 --end 2026-12-31
  python insurance_cli.py policy list
  python insurance_cli.py claim submit --policy-id 1 --amount 3500 \\
      --date 2026-02-15 --description "Car accident"
  python insurance_cli.py claim approve --claim-id 1 --amount 3150
  python insurance_cli.py loss-ratio --policy-id 1
  python insurance_cli.py portfolio
        """
    )
    subs = parser.add_subparsers(dest="command")

    # seed
    subs.add_parser("seed", help="Insert demo data")

    # customer
    cust_p = subs.add_parser("customer", help="Customer management")
    cust_sub = cust_p.add_subparsers(dest="subcommand")
    add_p = cust_sub.add_parser("add")
    add_p.add_argument("--first-name", required=True)
    add_p.add_argument("--last-name", required=True)
    add_p.add_argument("--email", required=True)
    add_p.add_argument("--age", type=int, required=True)
    add_p.add_argument("--city", required=True)
    cust_sub.add_parser("list")

    # policy
    pol_p = subs.add_parser("policy", help="Policy management")
    pol_sub = pol_p.add_subparsers(dest="subcommand")
    pol_create = pol_sub.add_parser("create")
    pol_create.add_argument("--customer-id", type=int, required=True)
    pol_create.add_argument("--type", required=True,
                             choices=["AUTO","HOME","HEALTH","LIFE"])
    pol_create.add_argument("--coverage", required=True)
    pol_create.add_argument("--deductible", default="500")
    pol_create.add_argument("--premium", default=None,
                             help="Leave blank for auto-calculation")
    pol_create.add_argument("--start", dest="start_date", required=True)
    pol_create.add_argument("--end", dest="end_date", required=True)
    pol_list = pol_sub.add_parser("list")
    pol_list.add_argument("--customer-id", type=int, default=None)

    # claim
    clm_p = subs.add_parser("claim", help="Claim management")
    clm_sub = clm_p.add_subparsers(dest="subcommand")
    sub_p = clm_sub.add_parser("submit")
    sub_p.add_argument("--policy-id", type=int, required=True)
    sub_p.add_argument("--amount", required=True)
    sub_p.add_argument("--date", required=True)
    sub_p.add_argument("--description", required=True)
    apr_p = clm_sub.add_parser("approve")
    apr_p.add_argument("--claim-id", type=int, required=True)
    apr_p.add_argument("--amount", required=True)
    rej_p = clm_sub.add_parser("reject")
    rej_p.add_argument("--claim-id", type=int, required=True)

    # analytics
    lr_p = subs.add_parser("loss-ratio", help="Calculate S/P ratio for a policy")
    lr_p.add_argument("--policy-id", type=int, required=True)
    subs.add_parser("portfolio", help="Portfolio summary")

    args = parser.parse_args()

    if args.command == "seed":
        cmd_seed(args, db)
    elif args.command == "customer":
        if args.subcommand == "add":
            cmd_customer_add(args, db)
        elif args.subcommand == "list":
            cmd_customer_list(args, db)
    elif args.command == "policy":
        if args.subcommand == "create":
            cmd_policy_create(args, db)
        elif args.subcommand == "list":
            cmd_policy_list(args, db)
    elif args.command == "claim":
        if args.subcommand == "submit":
            cmd_claim_submit(args, db)
        elif args.subcommand == "approve":
            cmd_claim_approve(args, db)
        elif args.subcommand == "reject":
            cmd_claim_reject(args, db)
    elif args.command == "loss-ratio":
        cmd_loss_ratio(args, db)
    elif args.command == "portfolio":
        cmd_portfolio(args, db)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
