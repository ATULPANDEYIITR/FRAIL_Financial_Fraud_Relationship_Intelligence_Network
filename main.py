"""ASGI entry point. Run with: uvicorn main:app --reload"""
from src.frail.api import app

__all__ = ["app"]


def main() -> None:
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
