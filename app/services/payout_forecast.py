"""Read-only, 25-month payout estimates for a user's active referral tree."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select

from ..constants import REFERRAL_RATES_BPS
from ..extensions import db
from ..models import Investment, User, Wallet
from ..utils import add_months, basis_points, utc_today

OWN_MONTHLY_RATE_BPS = 500


def build_payout_forecast(
    *,
    user: User,
    own_capital_cents: int,
    referral_members: list,
    months: int = 25,
) -> list[dict]:
    """Estimate monthly earnings split between the 1st and 16th runs.

    The user's estimate is 5% of available wallet cash plus active position
    principal. Each affiliate rate is applied to that affiliate's own available
    cash plus active position principal. This fixed-balance forecast does not
    compound, subtract future withdrawals, or create ledger credits.
    """
    today = utc_today()
    first_month = date(today.year, today.month, 1)
    if today.day > 16:
        first_month = add_months(first_month, 1)

    member_levels = {member.user.id: member.level for member in referral_members}
    affiliate_capital = {user_id: 0 for user_id in member_levels}
    if member_levels:
        principal_rows = db.session.execute(
            select(Investment.user_id, func.sum(Investment.principal_cents))
            .where(
                Investment.tenant_id == user.tenant_id,
                Investment.user_id.in_(member_levels),
                Investment.status == "active",
            )
            .group_by(Investment.user_id)
        ).all()
        for user_id, amount_cents in principal_rows:
            affiliate_capital[user_id] += int(amount_cents or 0)

        wallet_rows = db.session.execute(
            select(Wallet.user_id, Wallet.available_balance_cents).where(
                Wallet.tenant_id == user.tenant_id,
                Wallet.user_id.in_(member_levels),
            )
        ).all()
        for user_id, amount_cents in wallet_rows:
            affiliate_capital[user_id] += int(amount_cents or 0)

    own_monthly_cents = basis_points(own_capital_cents, OWN_MONTHLY_RATE_BPS)
    affiliate_monthly_cents = sum(
        basis_points(
            capital_cents,
            REFERRAL_RATES_BPS[member_levels[user_id] - 1],
        )
        for user_id, capital_cents in affiliate_capital.items()
        if 1 <= member_levels[user_id] <= len(REFERRAL_RATES_BPS)
    )

    projection: list[dict] = []
    for offset in range(months):
        period = add_months(first_month, offset)
        first_date = period.replace(day=1)
        sixteenth_date = period.replace(day=16)
        first_is_upcoming = first_date >= today
        sixteenth_is_upcoming = sixteenth_date >= today

        own_first = own_monthly_cents // 2 if first_is_upcoming else 0
        own_sixteenth = (
            own_monthly_cents - own_monthly_cents // 2
            if sixteenth_is_upcoming
            else 0
        )
        affiliate_first = affiliate_monthly_cents // 2 if first_is_upcoming else 0
        affiliate_sixteenth = (
            affiliate_monthly_cents - affiliate_monthly_cents // 2
            if sixteenth_is_upcoming
            else 0
        )
        first_total = own_first + affiliate_first
        sixteenth_total = own_sixteenth + affiliate_sixteenth
        projection.append(
            {
                "month": period,
                "first_date": first_date if first_is_upcoming else None,
                "sixteenth_date": sixteenth_date if sixteenth_is_upcoming else None,
                "own_first_cents": own_first,
                "affiliate_first_cents": affiliate_first,
                "first_total_cents": first_total,
                "own_sixteenth_cents": own_sixteenth,
                "affiliate_sixteenth_cents": affiliate_sixteenth,
                "sixteenth_total_cents": sixteenth_total,
                "month_total_cents": first_total + sixteenth_total,
            }
        )
    return projection
