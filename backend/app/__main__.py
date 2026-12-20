"""Start the server: `python -m app` (from the backend/ folder)."""
import os

import uvicorn

from .main import create_app

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(create_app(), host=host, port=port)
