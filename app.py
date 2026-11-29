"""
One-command Python launcher for the Personal Air Budget & Schedule Optimizer.
Serves the FastAPI backend API + compiled React UI locally on http://127.0.0.1:8000,
and binds 0.0.0.0:$PORT automatically in cloud environments (Cloud Run, Render, Railway).
"""

from __future__ import annotations

import os
import uvicorn

if __name__ == "__main__":
    port_env = os.environ.get("PORT")
    port = int(port_env) if port_env else 8000
    host = os.environ.get("HOST") or ("0.0.0.0" if port_env else "127.0.0.1")

    print(f"Starting Personal Air Budget & Schedule Optimizer (Python FastAPI) on http://{host}:{port}")
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)
