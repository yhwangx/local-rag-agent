from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
from app.api import documents, chat, tools


FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Local RAG Agent",
        description="A lightweight local document assistant with RAG + Tool Calling",
        version="0.1.0",
    )

    # CORS — allow frontend dev server
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(tools.router)

    # Serve built frontend
    if os.path.exists(FRONTEND_DIR):
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
