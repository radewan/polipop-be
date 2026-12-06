from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.categories.models import Category
from src.config import settings
from src.products.models import Product
from src.transactions.models import Transaction, TransactionItem
from src.users.models import User
from src.utils import day_start_utc


def _change_percent(current: Decimal, previous: Decimal) -> float:
    if previous == 0:
        return 0.0 if current == 0 else 100.0
    return float((current - previous) / previous * 100)


async def sales_report(
    db: AsyncSession, user: User, start_date: date, end_date: date
) -> dict:
    duration = (end_date - start_date).days + 1
    previous_start = start_date - timedelta(days=duration)
    previous_end = start_date
    current_start_utc = day_start_utc(start_date)
    current_end_utc = day_start_utc(end_date + timedelta(days=1))
    previous_start_utc = day_start_utc(previous_start)
    previous_end_utc = day_start_utc(previous_end)

    async def transaction_totals(start, end):
        row = (await db.execute(
            select(
                func.coalesce(func.sum(Transaction.total), 0),
                func.count(Transaction.id),
            ).where(
                Transaction.user_id == user.id,
                Transaction.created_at >= start,
                Transaction.created_at < end,
            )
        )).one()
        return Decimal(row[0]), int(row[1])

    revenue, transaction_count = await transaction_totals(current_start_utc, current_end_utc)
    previous_revenue, previous_transaction_count = await transaction_totals(
        previous_start_utc, previous_end_utc
    )

    async def item_total(start, end):
        value = await db.scalar(
            select(func.coalesce(func.sum(TransactionItem.quantity), 0))
            .join(Transaction, Transaction.id == TransactionItem.transaction_id)
            .where(
                Transaction.user_id == user.id,
                Transaction.created_at >= start,
                Transaction.created_at < end,
            )
        )
        return Decimal(value)

    items_sold = await item_total(current_start_utc, current_end_utc)
    previous_items_sold = await item_total(previous_start_utc, previous_end_utc)

    daily_rows = (await db.execute(
        select(
            Transaction.created_at,
            Transaction.total,
        )
        .where(
            Transaction.user_id == user.id,
            Transaction.created_at >= current_start_utc,
            Transaction.created_at < current_end_utc,
        )
    )).all()
    daily_items = (await db.execute(
        select(
            Transaction.created_at,
            func.sum(TransactionItem.quantity),
        )
        .join(Transaction, Transaction.id == TransactionItem.transaction_id)
        .where(
            Transaction.user_id == user.id,
            Transaction.created_at >= current_start_utc,
            Transaction.created_at < current_end_utc,
        )
        .group_by(Transaction.created_at)
    )).all()
    timezone = ZoneInfo(settings.APP_TIMEZONE)
    daily_map = {}
    for created_at, amount in daily_rows:
        day = created_at.astimezone(timezone).date()
        values = daily_map.setdefault(day, {"revenue": Decimal(0), "transaction_count": 0, "items_sold": Decimal(0)})
        values["revenue"] += Decimal(amount)
        values["transaction_count"] += 1
    for created_at, quantity in daily_items:
        day = created_at.astimezone(timezone).date()
        daily_map.setdefault(day, {"revenue": Decimal(0), "transaction_count": 0, "items_sold": Decimal(0)})["items_sold"] += Decimal(quantity)

    top_rows = (await db.execute(
        select(
            TransactionItem.product_id,
            TransactionItem.product_name,
            Category.name,
            func.sum(TransactionItem.quantity),
            func.sum(TransactionItem.subtotal),
        )
        .join(Transaction, Transaction.id == TransactionItem.transaction_id)
        .outerjoin(Product, Product.id == TransactionItem.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .where(
            Transaction.user_id == user.id,
            Transaction.created_at >= current_start_utc,
            Transaction.created_at < current_end_utc,
        )
        .group_by(TransactionItem.product_id, TransactionItem.product_name, Category.name)
        .order_by(func.sum(TransactionItem.quantity).desc(), func.sum(TransactionItem.subtotal).desc())
        .limit(10)
    )).all()

    daily = []
    if transaction_count:
        for offset in range(duration):
            day = start_date + timedelta(days=offset)
            values = daily_map.get(day, {})
            daily.append({
                "date": day,
                "revenue": values.get("revenue", Decimal(0)),
                "items_sold": values.get("items_sold", Decimal(0)),
                "transaction_count": values.get("transaction_count", 0),
            })

    average = revenue / transaction_count if transaction_count else Decimal(0)
    return {
        "start_date": start_date,
        "end_date": end_date,
        "summary": {
            "revenue": revenue,
            "items_sold": items_sold,
            "transaction_count": transaction_count,
            "average_transaction": average,
            "revenue_change_percent": _change_percent(revenue, previous_revenue),
            "items_change_percent": _change_percent(items_sold, previous_items_sold),
            "transactions_change_percent": _change_percent(Decimal(transaction_count), Decimal(previous_transaction_count)),
        },
        "daily": daily,
        "top_products": [
            {"product_id": row[0], "name": row[1], "category": row[2], "items_sold": Decimal(row[3]), "revenue": Decimal(row[4])}
            for row in top_rows
        ],
    }
