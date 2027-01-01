"""Local runner for Halodoc MMIS Full-Stack Server."""
import uvicorn

from backend.config import APP_DEBUG, APP_HOST, APP_PORT

if __name__ == "__main__":
    uvicorn.run(
        "backend.app:app",
        host=APP_HOST,
        port=APP_PORT,
        reload=APP_DEBUG,
    )
