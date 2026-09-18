from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.v1.router import api_router
from app.vectorstore.store import close_chroma_client
from core.config import get_settings
from core.db import close_pool

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_pool()
    close_chroma_client()


app = FastAPI(title="ShiruVox", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8796, log_level="info", reload=False)
