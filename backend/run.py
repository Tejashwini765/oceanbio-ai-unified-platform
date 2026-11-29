"""Convenience entry point script for running the FastAPI application."""

import uvicorn
import os
import sys

# Ensure backend root is in Python module search path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)


def main():
    """Runs uvicorn server for local development."""
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )


if __name__ == "__main__":
    main()
