import time
from fastapi import Request, HTTPException, status
from app.core.config import settings
from typing import Dict

client_requests: Dict[str, list[float]] = {}


async def rate_limiter(request: Request):
    """Зависимость для ограничения количества запросов по IP-адресу."""
    client_ip = request.headers.get("X-Forwarded-For") or request.client.host

    current_time = time.time()
    one_minute_ago = current_time - 60

    if client_ip not in client_requests:
        client_requests[client_ip] = []

    client_requests[client_ip] = [
        timestamp for timestamp in client_requests[client_ip] if timestamp > one_minute_ago
    ]

    if len(client_requests[client_ip]) >= settings.RATE_LIMIT_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Слишком много запросов. Пожалуйста, подождите минуту."
        )
    client_requests[client_ip].append(current_time)
