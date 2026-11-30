from fastapi import FastAPI

from .api.matches import router as matches_router
from .api.products import router as products_router
from .api.matching_jobs import router as matching_jobs_router
from .api.auth import router as auth_router
from .api.food_items import router as food_items_router

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from .api.recalls import router as recalls_router

app = FastAPI(title="Personalized FDA Food-Recall System")

app.include_router(matches_router)
app.include_router(products_router)
app.include_router(matching_jobs_router)
app.include_router(auth_router)
app.include_router(food_items_router)
app.include_router(recalls_router)

@app.get("/health")
def health():
    return {"status": "ok"}

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

app.mount(
    "/frontend",
    StaticFiles(directory=str(FRONTEND_DIR)),
    name="frontend",
)