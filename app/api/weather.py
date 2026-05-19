import csv
import io
import aiohttp
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.weather import WeatherQuery
from app.schemas.weather import WeatherResponse, WeatherHistoryList
from app.services.weather_service import WeatherService
from app.api.deps import rate_limiter

router = APIRouter(prefix="/weather", tags=["Weather"])


@router.get("", response_model=WeatherResponse, dependencies=[Depends(rate_limiter)])
async def get_weather(
        request: Request,
        city: str = Query(..., description="Название города"),
        unit: Literal["celsius", "fahrenheit"] = Query("celsius", description="Единица измерения"),
        db: AsyncSession = Depends(get_db)
):
    """Получить текущую погоду для указанного города."""
    client_ip = request.headers.get("X-Forwarded-For") or request.client.host

    weather_data = await WeatherService.get_weather(
        db=db,
        city=city,
        unit=unit,
        user_ip=client_ip
    )
    return weather_data


@router.get("/history", response_model=WeatherHistoryList)
async def get_history(
        page: int = Query(1, ge=1, description="Номер страницы"),
        size: int = Query(10, ge=1, le=100, description="Количество элементов на странице"),
        city: str = Query(None, description="Фильтр по названию города"),
        date_from: datetime = Query(None, description="Фильтр даты ОТ"),
        date_to: datetime = Query(None, description="Фильтр даты ДО"),
        db: AsyncSession = Depends(get_db)
):
    """Получить историю запросов погоды с фильтрацией и пагинацией."""
    count_query = select(func.count()).select_from(WeatherQuery)

    if city:
        count_query = count_query.where(WeatherQuery.city.ilike(f"%{city}%"))
    if date_from:
        count_query = count_query.where(WeatherQuery.created_at >= date_from)
    if date_to:
        count_query = count_query.where(WeatherQuery.created_at <= date_to)

    count_result = await db.execute(count_query)
    total = count_result.scalar() or 0

    data_query = select(WeatherQuery)

    if city:
        data_query = data_query.where(WeatherQuery.city.ilike(f"%{city}%"))
    if date_from:
        data_query = data_query.where(WeatherQuery.created_at >= date_from)
    if date_to:
        data_query = data_query.where(WeatherQuery.created_at <= date_to)

    offset_value = (page - 1) * size

    data_query = data_query.order_by(WeatherQuery.created_at.desc()).offset(offset_value).limit(size)

    data_result = await db.execute(data_query)
    items = data_result.scalars().all()

    return {
        "total": total,
        "page": page,
        "size": size,
        "items": items
    }


@router.get("/export/csv")
async def export_csv(
        city: str = Query(None, description="Фильтр по названию города"),
        date_from: datetime = Query(None, description="Фильтр даты ОТ"),
        date_to: datetime = Query(None, description="Фильтр даты ДО"),
        db: AsyncSession = Depends(get_db)
):
    """Выгрузить историю запросов в формате CSV."""
    query = select(WeatherQuery).order_by(WeatherQuery.created_at.desc())

    if city:
        query = query.where(WeatherQuery.city.ilike(f"%{city}%"))
    if date_from:
        query = query.where(WeatherQuery.created_at >= date_from)
    if date_to:
        query = query.where(WeatherQuery.created_at <= date_to)

    result = await db.execute(query)
    queries_from_db = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["ID", "City", "Temperature", "Description", "Unit", "Timestamp", "Served From Cache", "User IP"])

    for item in queries_from_db:
        writer.writerow([
            item.id,
            item.city,
            item.temperature,
            item.description,
            item.unit,
            item.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            item.served_from_cache,
            item.user_ip
        ])

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=weather_history.csv"}
    )


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """Проверка работы база данных и внешнего API."""
    status_report = {
        "status": "healthy",
        "database": "unhealthy",
        "external_api": "unhealthy"
    }

    try:
        await db.execute(select(1))
        status_report["database"] = "healthy"
    except Exception:
        status_report["status"] = "unhealthy"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get("https://api.openweathermap.org", timeout=2) as response:
                if response.status < 500:
                    status_report["external_api"] = "healthy"
    except Exception:
        status_report["status"] = "unhealthy"

    if status_report["status"] == "unhealthy":
        return StreamingResponse(
            iter([str(status_report)]),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            media_type="application/json"
        )

    return status_report
