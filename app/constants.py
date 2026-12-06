"""Domain constants shared by routes, services, templates and tests."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    min_cents: int
    term_months: int
    monthly_rate_bps: int
    description: str
    accent: str
    risk: str = "Illustrative"

    @property
    def monthly_rate_percent(self) -> str:
        return f"{self.monthly_rate_bps / 100:.2f}%"

    @property
    def annual_rate_percent(self) -> str:
        # A simple annualisation for display only; not a promise of compounding.
        return f"{self.monthly_rate_bps * 12 / 100:.2f}%"


# The monthly rates are deliberately illustrative. They are stored in basis
# points (1 bps = 0.01%) so all calculations stay in integers.
PLANS: dict[str, Plan] = {
    "foundation": Plan(
        code="foundation",
        name="Foundation",
        min_cents=10_000,
        term_months=6,
        monthly_rate_bps=75,
        description="A shorter cycle for learning the mechanics of scheduled payouts.",
        accent="gold",
    ),
    "meridian": Plan(
        code="meridian",
        name="Meridian",
        min_cents=100_000,
        term_months=12,
        monthly_rate_bps=125,
        description="The balanced demo portfolio with a twelve-month distribution schedule.",
        accent="amber",
    ),
    "summit": Plan(
        code="summit",
        name="Summit",
        min_cents=500_000,
        term_months=24,
        monthly_rate_bps=175,
        description="A longer illustrated horizon for testing multi-year ledger projections.",
        accent="warm",
    ),
}

PLAN_CHOICES = [(plan.code, plan.name) for plan in PLANS.values()]


# --------------------------------------------------------------------------
# Deposit and withdrawal economics
# --------------------------------------------------------------------------
# Each account tier sets a spot bonus. Verified deposits also accrue $0.30 per
# day. Withdrawals are requested as net payout; the 1% fee is added to the hold.
DAILY_GROWTH_CENTS_PER_DEPOSIT = 30
WITHDRAWAL_FEE_BPS = 100
PAYOUT_RUN_DAYS = (10, 20)


# Referral commission schedule
# --------------------------------------------------------------------------
# Level 1 = the investor's direct referrer; level 2 = that person's referrer,
# and so on. Each entry is a percentage of the *investor's principal* expressed
# in basis points. The tree stops after five levels.
REFERRAL_RATES_BPS: tuple[int, ...] = (200, 100, 50, 25, 25)

REFERRAL_LEVELS = tuple(
    {
        "level": index + 1,
        "rate_bps": rate,
        "rate_percent": f"{rate / 100:.2f}%",
    }
    for index, rate in enumerate(REFERRAL_RATES_BPS)
)


# Account packages selected during registration. Monthly returns are quoted at
# a $1,000 / ₹105,000 reference amount and scale with each account's deposit.
# The minimum deposit is $500; USD/INR equivalents use the PDF's fixed rate.
INR_PER_USD = 105


@dataclass(frozen=True)
class AccountTier:
    code: str
    name: str
    entry_amount_usd_cents: int
    entry_amount_inr: int
    minimum_deposit_usd_cents: int
    minimum_deposit_inr: int
    spot_bonus_bps: int
    monthly_return_inr: int
    monthly_return_usd_cents: int
    term_months: int
    referral_rates_bps: tuple[int, ...]
    description: str
    payout_days: tuple[int, int] = (10, 20)


TIERS: dict[str, AccountTier] = {
    "tier1": AccountTier(
        code="tier1",
        name="Tier 1",
        entry_amount_usd_cents=100_000,
        entry_amount_inr=105_000,
        minimum_deposit_usd_cents=50_000,
        minimum_deposit_inr=52_500,
        spot_bonus_bps=300,
        monthly_return_inr=15_000,
        monthly_return_usd_cents=14_286,
        term_months=10,
        referral_rates_bps=(200, 100, 50, 25, 25),
        description="₹15,000 monthly for 10 months, split across the 10th and 20th.",
    ),
    "tier2": AccountTier(
        code="tier2",
        name="Tier 2",
        entry_amount_usd_cents=100_000,
        entry_amount_inr=105_000,
        minimum_deposit_usd_cents=50_000,
        minimum_deposit_inr=52_500,
        spot_bonus_bps=500,
        monthly_return_inr=10_000,
        monthly_return_usd_cents=9_524,
        term_months=20,
        referral_rates_bps=(225, 175, 125, 75, 25),
        description="₹10,000 monthly for 20 months, split across the 10th and 20th.",
    ),
}
TIER_CHOICES = [(tier.code, tier.name) for tier in TIERS.values()]
REFERRAL_RATES_BY_TIER = {
    code: tier.referral_rates_bps for code, tier in TIERS.items()
}


# Payment networks used by the manual deposit/withdrawal flow.
NETWORKS: dict[str, str] = {
    "ethereum": "Ethereum (ERC-20)",
    "bitcoin": "Bitcoin",
    "solana": "Solana",
}
NETWORK_CHOICES = list(NETWORKS.items())


# Seeded in development by ``flask --app run.py init-db --seed``. Never ship
# these credentials or seed data into a production database.
DEMO_ACCOUNTS = (
    {"name": "Alex Morgan", "email": "alex@sigma.demo", "role": "Workspace owner"},
    {"name": "Maya Chen", "email": "maya@sigma.demo", "role": "Level 1 · invited by Alex"},
    {"name": "Jonas Reed", "email": "jonas@sigma.demo", "role": "Level 1 · invited by Maya"},
    {"name": "Priya Shah", "email": "priya@sigma.demo", "role": "Level 2 · invited by Jonas"},
    {"name": "Leo Park", "email": "leo@sigma.demo", "role": "Level 3 · invited by Priya"},
    {"name": "Noor Haddad", "email": "noor@sigma.demo", "role": "Level 4 · invited by Leo"},
    {"name": "Elena Rossi", "email": "elena@sigma.demo", "role": "Level 5 · invited by Noor"},
    {"name": "Admin User", "email": "admin@sigma.demo", "role": "admin"},
)


TRANSACTION_KIND_LABELS = {
    "deposit": "Deposit",
    "withdrawal": "Withdrawal",
    "withdrawal_refund": "Withdrawal refund",
    "investment": "Position allocation",
    "return": "Distribution credit",
    "referral": "Referral commission",
}

TRANSACTION_STATUS_LABELS = {
    "pending": "Pending",
    "completed": "Completed",
    "rejected": "Rejected",
    "failed": "Failed",
}

INVESTMENT_STATUS_LABELS = {
    "active": "Active",
    "matured": "Matured",
    "cancelled": "Cancelled",
}
