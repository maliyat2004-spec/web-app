"""Entry point. Local: `python wsgi.py`. Render/production: `gunicorn wsgi:app`."""
import os

from dotenv import load_dotenv

load_dotenv()  # reads .env in local development; ignored if the file doesn't exist

from spendwise import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")
