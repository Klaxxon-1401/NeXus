"""Read-only, 25-month payout estimates for a user's active referral tree."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select

from ..constants import REFERRAL_RATES_BPS
from ..extensions import db
from ..models import Investment, Transaction, User, Wallet
from ..utils import add_months, basis_points, utc_today

OWN_MONTHLY_RATE_BPS = 500
DEPOSIT_DELAY_DAYS = 14
FIRST_RUN_DAY = 15


def _second_run_day(period: date) -> int:
    # The second payout is on the 30th, except February, which uses the 28th.
    return 28 if period.month == 2 else 30


def _next_payout_on_or_after(eligible_on: date) -> date:
    """Round a deposit's 14-day release date forward to a payout run."""
    period = eligible_on.replace(day=1)
    if eligible_on.day <= FIRST_RUN_DAY:
        return period.replace(day=FIRST_RUN_DAY)
    if eligible_on.day <= _second_run_day(period):
        return period.replace(day=_second_run_day(period))
    return add_months(period, 1).replace(day=FIRST_RUN_DAY)


def _installment(capital_cents: int, monthly_rate_bps: int, *, first: bool) -> int:
    monthly_cents = basis_points(capital_cents, monthly_rate_bps)
    first_installment = monthly_cents // 2
    return first_installment if first else monthly_cents - first_installment


def build_payout_forecast(
    *,
    user: User,
    own_capital_cents: int,
    referral_members: list,
    months: int = 25,
) -> list[dict]:
    """Estimate twice-monthly payouts, delaying each verified deposit 14 days.

    A deposit starts its delay when the admin verifies and credits it. It first
    contributes on the next 15th or 30th run after those 14 days (February uses
    the 28th). Existing capital stays in the baseline; newly released deposits
    join the relevant user's forecast from their first eligible run onward.
    Balances remain fixed for this estimate: projected earnings do not compound.
    """
    today = utc_today()
    first_month = date(today.year, today.month, 1)

    member_levels = {member.user.id: member.level for member in referral_members}
    member_ids = list(member_levels)
    capital_by_user = {user.id: max(0, own_capital_cents)}
    if member_ids:
        principal_rows = db.session.execute(
            select(Investment.user_id, func.sum(Investment.principal_cents))
            .where(
                Investment.tenant_id == user.tenant_id,
                Investment.user_id.in_(member_ids),
                Investment.status == "active",
            )
            .group_by(Investment.user_id)
        ).all()
        for user_id, amount_cents in principal_rows:
            capital_by_user[user_id] = int(amount_cents or 0)

        wallet_rows = db.session.execute(
            select(Wallet.user_id, Wallet.available_balance_cents).where(
                Wallet.tenant_id == user.tenant_id,
                Wallet.user_id.in_(member_ids),
            )
        ).all()
        for user_id, amount_cents in wallet_rows:
            capital_by_user[user_id] = capital_by_user.get(user_id, 0) + int(
                amount_cents or 0
            )

    forecast_user_ids = [user.id, *member_ids]
    deposits = db.session.scalars(
        select(Transaction)
        .where(
            Transaction.tenant_id == user.tenant_id,
            Transaction.user_id.in_(forecast_user_ids),
            Transaction.kind == "deposit",
            Transaction.status == "completed",
        )
        .order_by(Transaction.settled_at.asc(), Transaction.created_at.asc())
    ).all()

    # Only deposits whose first eligible run is still in the future (or today)
    # need to be separated from the current capital baseline.
    delayed_by_user: dict[object, list[dict]] = {user_id: [] for user_id in forecast_user_ids}
    for deposit in deposits:
        settled_at = deposit.settled_at or deposit.created_at
        if settled_at is None:
            continue
        eligible_on = settled_at.date() + timedelta(days=DEPOSIT_DELAY_DAYS)
        first_payout = _next_payout_on_or_after(eligible_on)
        if first_payout >= today:
            delayed_by_user.setdefault(deposit.user_id, []).append(
                {
                    "amount_cents": deposit.amount_cents,
                    "first_payout": first_payout,
                }
            )

    # Keep the delayed lots within the user's current capital. This avoids
    # forecasting a deposit that has since been spent or withdrawn.
    baseline_capital: dict[object, int] = {}
    for user_id, capital_cents in capital_by_user.items():
        delayed = delayed_by_user.get(user_id, [])
        remaining_to_delay = max(0, capital_cents)
        for deposit in delayed:
            delayed_cents = min(deposit["amount_cents"], remaining_to_delay)
            deposit["amount_cents"] = delayed_cents
            remaining_to_delay -= delayed_cents
        delayed_by_user[user_id] = [
            deposit for deposit in delayed if deposit["amount_cents"] > 0
        ]
        baseline_capital[user_id] = remaining_to_delay

    def payout_for_run(payout_date: date, *, first: bool) -> tuple[int, int]:
        own_amount = _installment(
            baseline_capital.get(user.id, 0), OWN_MONTHLY_RATE_BPS, first=first
        )
        for deposit in delayed_by_user.get(user.id, []):
            if deposit["first_payout"] <= payout_date:
                own_amount += _installment(
                    deposit["amount_cents"], OWN_MONTHLY_RATE_BPS, first=first
                )

        affiliate_amount = 0
        for member_id, level in member_levels.items():
            if not 1 <= level <= len(REFERRAL_RATES_BPS):
                continue
            rate_bps = REFERRAL_RATES_BPS[level - 1]
            affiliate_amount += _installment(
                baseline_capital.get(member_id, 0), rate_bps, first=first
            )
            for deposit in delayed_by_user.get(member_id, []):
                if deposit["first_payout"] <= payout_date:
                    affiliate_amount += _installment(
                        deposit["amount_cents"], rate_bps, first=first
                    )
        return own_amount, affiliate_amount

    projection: list[dict] = []
    for offset in range(months):
        period = add_months(first_month, offset)
        first_date = period.replace(day=FIRST_RUN_DAY)
        second_date = period.replace(day=_second_run_day(period))
        first_upcoming = first_date >= today
        second_upcoming = second_date >= today

        own_first, affiliate_first = (
            payout_for_run(first_date, first=True)
            if first_upcoming
            else (0, 0)
        )
        own_second, affiliate_second = (
            payout_for_run(second_date, first=False)
            if second_upcoming
            else (0, 0)
        )
        first_total = own_first + affiliate_first
        second_total = own_second + affiliate_second
        projection.append(
            {
                "month": period,
                "first_date": first_date if first_upcoming else None,
                "second_date": second_date if second_upcoming else None,
                "own_first_cents": own_first,
                "affiliate_first_cents": affiliate_first,
                "first_total_cents": first_total,
                "own_second_cents": own_second,
                "affiliate_second_cents": affiliate_second,
                "second_total_cents": second_total,
                "month_total_cents": first_total + second_total,
            }
        )
    return projection
