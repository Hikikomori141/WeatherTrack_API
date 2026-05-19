from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import List


class WeatherResponse(BaseModel):
    """Схема ответа с данными о погоде."""
    id: int
    city: str
    temperature: float
    description: str
    unit: str
    created_at: datetime
    served_from_cache: bool

    model_config = ConfigDict(from_attributes=True)


class WeatherHistoryList(BaseModel):
    """Схема для списка истории запросов с пагинацией."""
    total: int
    page: int
    size: int
    items: List[WeatherResponse]
