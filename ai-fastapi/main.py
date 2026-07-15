# main.py
import uvicorn
from fastapi import FastAPI

from app.routes.analysis_route import router as analysis_router
from app.routes.comparison_route import router as comparison_router
from app.routes.pricing_route import router as pricing_router
from app.routes.upgrade_route import router as upgrade_router


app = FastAPI(
    title="Laptop Performance API",
    description="API to submit laptop performance analysis and AI evaluation",
    version="1.0.0"
)

# Include your routes
app.include_router(analysis_router)
app.include_router(comparison_router)
app.include_router(pricing_router)
app.include_router(upgrade_router)

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust this in production to specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Optional: root endpoint


@app.get("/")
def root():
    return {"message": "API is running!"}


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
