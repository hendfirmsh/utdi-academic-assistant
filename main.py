"""UTDI Academic Assistant - Main application entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from core.config import settings, get_project_root
from core.logging_manager import logger
from core.database.db import init_db, verify_db
from core.api.v1.routes import router as v1_router

STATIC_DIR = get_project_root() / "static"
DASHBOARD_HTML = STATIC_DIR / "index.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME}...")
    init_db()
    if verify_db():
        logger.info("Database verified and ready.")
    else:
        logger.error("Database verification failed!")
    yield
    logger.info(f"Shutting down {settings.APP_NAME}...")


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Personal AI agent for UTDI E-Learning academic management. "
        "Local dashboard available at /dashboard."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS - restrict to localhost
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router)

if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "docs": "/docs",
        "dashboard": "/dashboard",
    }


@app.get("/dashboard", include_in_schema=False)
@app.get("/dashboard/", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD_HTML, media_type="text/html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
