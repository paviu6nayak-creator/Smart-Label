from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.config import APP_NAME, APP_VERSION, FRONTEND_DIST
from backend.app.routers.product import router as product_router
from backend.app.routers.report import router as report_router
from backend.app.routers.verify import router as verify_router
from backend.app.routers.auth import router as auth_router

app = FastAPI(title=APP_NAME, version=APP_VERSION)

# Allow React frontend to communicate with Python backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(product_router)
app.include_router(report_router)
app.include_router(verify_router)
app.include_router(auth_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


# After "npm run build", the website is served from the same address as the API.
# This is mounted last so that it never hides an API route.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="website")
