# ISSB FastAPI App

Quick start:

1. Create a Python venv and install dependencies:

```bash
python -m venv .venv
. .venv/bin/activate   # or .\.venv\Scripts\Activate.ps1 on Windows
pip install -r requirements.txt
```

2. Configure `.env` in project root (we created a starter `.env` already). Update `SECRET_KEY` and any API keys.

3. Run locally:

```bash
./run.sh    # on WSL / macOS / Linux
# or
./run.ps1   # on Windows PowerShell
```

4. Open http://localhost:8000

Notes:
- The app reads `.env` automatically in `auth.py`.
- Data is stored in MongoDB using `MONGODB_URI` and `MONGODB_DATABASE` from `.env`.
- Chatbot uses Google Gemini; set `GEMINI_API_KEY` in `.env` and ensure `google.genai` is installed if you need that feature.
