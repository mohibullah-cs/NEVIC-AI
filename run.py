"""Start NEVIC AI with Uvicorn: python run.py"""
import logging
import os
import threading
import webbrowser

import uvicorn

from nevic.config import load_settings
from nevic.server import create_app


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    app = create_app(settings)
    url = f"http://{settings.host}:{settings.port}"
    print(f"\n  NEVIC AI is running at {url}   (Ctrl+C to stop)")
    if not settings.has_api_key:
        print("  Warning: GROQ_API_KEY is not set. Add it to .env and restart.")
    if os.getenv("NEVIC_NO_BROWSER") != "1":
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
