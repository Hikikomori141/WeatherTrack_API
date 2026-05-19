from datetime import datetime
from sqlalchemy import String, DateTime, Float, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.database.session import Base


class WeatherQuery(Base):
    """Модель истории запросов погоды (weather_queries)."""
    __tablename__ = "weather_queries"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    city: Mapped[str] = mapped_column(String(100), index=True)
    temperature: Mapped[float] = mapped_column(Float)
    description: Mapped[str] = mapped_column(String(255))
    unit: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    served_from_cache: Mapped[bool] = mapped_column(Boolean, default=False)
    user_ip: Mapped[str] = mapped_column(String(45))
