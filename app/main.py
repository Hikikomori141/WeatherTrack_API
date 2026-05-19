import time
import logging
from fastapi import FastAPI, Request
from app.api.weather import router as weather_router
from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("weather_app")

app = FastAPI(
    title="WeatherTrack API",
    description="API для отслеживания погоды и сохранения истории запросов"
)


@app.middleware("http")
async def log_requests_middleware(request: Request, call_next):
    start_time = time.time()

    method = request.method
    path = request.url.path
    client_ip = request.headers.get("X-Forwarded-For") or request.client.host

    logger.info(f"event=request_start method={method} path={path} client_ip={client_ip}")

    try:
        response = await call_next(request)

        process_time = (time.time() - start_time) * 1000

        logger.info(
            f"event=request_end method={method} path={path} "
            f"status_code={response.status_code} latency={process_time:.2f}ms"
        )
        return response

    except Exception as exc:
        process_time = (time.time() - start_time) * 1000
        logger.error(
            f"event=request_error method={method} path={path} "
            f"error='{str(exc)}' latency={process_time:.2f}ms"
        )
        raise exc


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Для работы перейдите на документацию /docs"
    }


app.include_router(weather_router)
