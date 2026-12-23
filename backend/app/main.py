from fastapi import FastAPI

from backend.app.config import APP_NAME, APP_VERSION
from backend.app.routers.product import router as product_router
from backend.app.routers.report import router as report_router
from backend.app.routers.verify import router as verify_router

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.include_router(product_router)
app.include_router(report_router)
app.include_router(verify_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}
