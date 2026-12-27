from fastapi import FastAPI
<<<<<<< HEAD
=======
from fastapi.middleware.cors import CORSMiddleware
>>>>>>> tejas-smart-label

from backend.app.config import APP_NAME, APP_VERSION
from backend.app.routers.product import router as product_router
from backend.app.routers.report import router as report_router
from backend.app.routers.verify import router as verify_router

app = FastAPI(title=APP_NAME, version=APP_VERSION)
<<<<<<< HEAD
=======

# Allow React frontend to communicate with Python backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

>>>>>>> tejas-smart-label
app.include_router(product_router)
app.include_router(report_router)
app.include_router(verify_router)


@app.get("/health")
def health_check() -> dict[str, str]:
<<<<<<< HEAD
    """Return service health status."""
    return {"status": "ok"}
=======
    return {"status": "ok"}
>>>>>>> tejas-smart-label
