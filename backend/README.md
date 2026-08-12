# GTIS Backend

This backend provides a local-first MVP for the Government Tender Intelligence System.

## Run

```bash
pip install -r requirements.txt
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

## Notes

- PostgreSQL must be running locally.
- Create a database named `gtis_db`.
- Ollama should be reachable at `http://localhost:11434` for AI features.
