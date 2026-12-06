"""Start the container API after applying database migrations."""

import os

import uvicorn

from migrate import migrate


if __name__ == "__main__":
    port = int(os.getenv("PORT") or "8000")
    migrate()
    uvicorn.run("main:app", host="0.0.0.0", port=port)
