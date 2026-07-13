from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine
from app.routers import auth_router, keys, check, usage, billing_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Verdict API",
    description="Checks LLM responses for hallucinations and corrects them before delivery.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this to your app's real origin before production use
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(keys.router)
app.include_router(check.router)
app.include_router(usage.router)
app.include_router(billing_router.router)


@app.get("/health")
def health():
    return {"status": "ok"}


# Serves the dashboard at http://localhost:8000/dashboard.html
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
