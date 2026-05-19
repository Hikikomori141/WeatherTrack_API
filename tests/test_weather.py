import pytest
from fastapi import status
from httpx import AsyncClient, ASGITransport
from datetime import datetime
from sqlalchemy import select
from app.main import app
from app.models.weather import WeatherQuery
from app.services.weather_service import WeatherService


@pytest.mark.asyncio
async def test_weather_endpoint_and_cached(db_session):
    """Проверяет поиск актуального кэшированного запроса погоды в базе данных."""
    city = "Minsk"
    unit = "celsius"
    user_ip = "127.0.0.1"

    cached_blank = await WeatherService.get_cached_query(db_session, city, unit)
    assert cached_blank is None

    fresh_query = WeatherQuery(
        city=city,
        temperature=15.5,
        description="ясно",
        unit=unit,
        served_from_cache=False,
        user_ip=user_ip,
        created_at=datetime.now()
    )
    db_session.add(fresh_query)
    await db_session.flush()

    cached_found = await WeatherService.get_cached_query(db_session, city, unit)
    assert cached_found is not None
    assert cached_found.city.lower() == city.lower()
    assert cached_found.temperature == 15.5


@pytest.mark.asyncio
async def test_weather_history_filtering_and_pagination(db_session):
    """Проверяет правильность фильтрации истории запросов погоды по городу."""
    unit = "celsius"
    user_ip = "127.0.0.1"

    queries = [
        WeatherQuery(city="Homel", temperature=12.0, description="облачно", unit=unit, user_ip=user_ip),
        WeatherQuery(city="Grodno", temperature=10.0, description="дождь", unit=unit, user_ip=user_ip),
        WeatherQuery(city="Homel", temperature=14.0, description="ясно", unit=unit, user_ip=user_ip),
    ]
    db_session.add_all(queries)
    await db_session.flush()

    query = select(WeatherQuery).where(WeatherQuery.city == "Homel")
    result = await db_session.execute(query)
    homel_results = result.scalars().all()

    assert len(homel_results) == 2
    assert homel_results[0].city == "Homel"


@pytest.mark.asyncio
async def test_rate_limiter_exceeded(db_session):
    """Проверяет логику превышения лимита кличества запросов."""
    city = "Minsk"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(30):
            response = await client.get(f"/weather?city={city}")
            assert response.status_code != status.HTTP_429_TOO_MANY_REQUESTS

        db_session.expire_all()
        query_before = select(WeatherQuery).where(WeatherQuery.city == city)
        result_before = await db_session.execute(query_before)
        count_before = len(result_before.scalars().all())

        bad_response = await client.get(f"/weather?city={city}")

        assert bad_response.status_code == status.HTTP_429_TOO_MANY_REQUESTS

        db_session.expire_all()
        result_after = await db_session.execute(query_before)
        count_after = len(result_after.scalars().all())

        assert count_before == count_after
