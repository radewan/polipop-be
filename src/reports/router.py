from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.exceptions import AppException
from src.reports import service
from src.reports.schemas import SalesReport
from src.schemas import DataResponse, ErrorResponse
from src.users.dependencies import get_current_user
from src.users.models import User

router = APIRouter()


@router.get(
    "/",
    response_model=DataResponse[SalesReport],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_sales_report(
    start_date: date = Query(..., description="YYYY-MM-DD"),
    end_date: date = Query(..., description="YYYY-MM-DD"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if start_date > end_date:
        raise AppException("start_date must not be after end_date", field="start_date")
    return {"data": await service.sales_report(db, user, start_date, end_date)}
