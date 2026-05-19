import time
import logging
import aiohttp
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status
from app.core.config import settings
from app.models.weather import WeatherQuery

logger = logging.getLogger("weather_app")


class WeatherService:
    """"Сервисный слой для управления отправкой запроса к внешнему API"""

    @staticmethod
    async def get_cached_query(db: AsyncSession, city: str, unit: str) -> WeatherQuery | None:
        """Ищет в базе данных запрос по городу за последние 5 минут."""
        time_stamp = datetime.now() - timedelta(minutes=5)

        query = select(WeatherQuery).where(
            WeatherQuery.city.ilike(city),
            WeatherQuery.unit == unit,
            WeatherQuery.created_at >= time_stamp
        ).order_by(WeatherQuery.created_at.desc()).limit(1)

        result = await db.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    async def fetch_from_api(city: str, unit: str) -> dict:
        """Асинхронный запрос к OpenWeatherMap API."""
        api_units = "metric" if unit == "celsius" else "imperial"

        url = "https://api.openweathermap.org/data/2.5/weather"
        params = {
            "q": city,
            "appid": settings.OPENWEATHER_API_KEY,
            "units": api_units,
            "lang": "ru"
        }

        api_start_time = time.time()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=5) as response:

                    api_latency = (time.time() - api_start_time) * 1000

                    logger.info(
                        f"event=external_api_call city={city} "
                        f"status_code={response.status} latency={api_latency:.2f}ms"
                    )

                    if response.status == 404:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"Город '{city}' не найден"
                        )
                    if response.status != 200:
                        raise HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail="Ошибка при обращении к сервису погоды"
                        )
                    return await response.json()
        except aiohttp.ClientError:
            api_latency = (time.time() - api_start_time) * 1000
            logger.error(f"event=external_api_error city={city} latency={api_latency:.2f}ms")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Сервис погоды временно недоступен"
            )

    @classmethod
    async def get_weather(cls, db: AsyncSession, city: str, unit: str, user_ip: str) -> WeatherQuery:
        """Проверяет кэш или делает новый запрос."""
        cached = await cls.get_cached_query(db, city, unit)

        if cached:
            new_query = WeatherQuery(
                city=cached.city,
                temperature=cached.temperature,
                description=cached.description,
                unit=unit,
                served_from_cache=True,
                user_ip=user_ip
            )

            db.add(new_query)
            await db.commit()
            await db.refresh(new_query)
            return new_query

        api_data = await cls.fetch_from_api(city, unit)

        temp = api_data["main"]["temp"]
        desc = api_data["weather"][0]["description"]
        city = city.strip().capitalize()

        new_query = WeatherQuery(
            city=city,
            temperature=temp,
            description=desc,
            unit=unit,
            served_from_cache=False,
            user_ip=user_ip
        )

        db.add(new_query)
        await db.commit()
        await db.refresh(new_query)
        return new_query
