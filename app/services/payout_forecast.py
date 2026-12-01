"""Read-only, 25-month forecast of daily deposit growth at payout dates."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from ..constants import DAILY_GROWTH_CENTS_PER_DEPOSIT, PAYOUT_RUN_DAYS
from ..extensions import db
from ..models import Transaction, User
from ..utils import add_months, utc_today


def build_payout_forecast(*, user: User, months: int = 25) -> list[dict]:
    """Forecast daily wallet credits through the 5th and 20th payout dates.

    The 1% deposit bonus is credited when a deposit is verified. This table
    estimates the $0.30 daily credits the user's verified deposits will add to
    their wallet between now and each payout date. It does not assume future
    deposits or future affiliate investments.
    """
    today = utc_today()
    deposits = db.session.scalars(
        select(Transaction).where(
            Transaction.tenant_id == user.tenant_id,
            Transaction.user_id == user.id,
            Transaction.kind == "deposit",
            Transaction.status == "completed",
        )
    ).all()
    deposit_count = sum(
        1 for deposit in deposits if deposit.details.get("daily_growth_enabled")
    )
    daily_credit_cents = deposit_count * DAILY_GROWTH_CENTS_PER_DEPOSIT

    first_month = date(today.year, today.month, 1)
    last_projected_day = today
    projection: list[dict] = []
    for offset in range(months):
        period = add_months(first_month, offset)
        payment_dates = [period.replace(day=day) for day in PAYOUT_RUN_DAYS]
        payout_values: list[tuple[date | None, int]] = []
        for payment_date in payment_dates:
            if payment_date < today:
                payout_values.append((None, 0))
                continue
            days = (payment_date - last_projected_day).days
            payout_values.append((payment_date, daily_credit_cents * days))
            last_projected_day = payment_date

        first_date, first_amount = payout_values[0]
        second_date, second_amount = payout_values[1]
        projection.append(
            {
                "month": period,
                "first_date": first_date,
                "second_date": second_date,
                "first_total_cents": first_amount,
                "second_total_cents": second_amount,
                "month_total_cents": first_amount + second_amount,
                "deposit_count": deposit_count,
                "daily_credit_cents": daily_credit_cents,
            }
        )
    return projection
