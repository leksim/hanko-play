from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import sessions
from .routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    sessions.SESSIONS_ROOT.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="pyHanko Interrupted Signing Playground", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
