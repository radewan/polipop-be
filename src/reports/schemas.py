from datetime import date
from decimal import Decimal
import uuid

from pydantic import BaseModel


class ReportSummary(BaseModel):
    revenue: Decimal
    items_sold: Decimal
    transaction_count: int
    average_transaction: Decimal
    revenue_change_percent: float
    items_change_percent: float
    transactions_change_percent: float


class DailyReport(BaseModel):
    date: date
    revenue: Decimal
    items_sold: Decimal
    transaction_count: int


class TopProduct(BaseModel):
    product_id: uuid.UUID | None
    name: str
    category: str | None
    items_sold: Decimal
    revenue: Decimal


class SalesReport(BaseModel):
    start_date: date
    end_date: date
    summary: ReportSummary
    daily: list[DailyReport]
    top_products: list[TopProduct]
