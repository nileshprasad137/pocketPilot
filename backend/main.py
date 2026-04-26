from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routes import gmail, chat, analytics, transactions, statements
import uvicorn

app = FastAPI(title="PocketPilot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(gmail.router,         prefix="/gmail",        tags=["gmail"])
app.include_router(chat.router,          prefix="/chat",         tags=["chat"])
app.include_router(analytics.router,     prefix="/analytics",    tags=["analytics"])
app.include_router(transactions.router,  prefix="/transactions", tags=["transactions"])
app.include_router(statements.router,    prefix="/statements",   tags=["statements"])


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
