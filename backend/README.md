# backend — API и чат инспектора

- `app/api.py` — FastAPI: лоты, очередь, группы, компании, `/methodology`, экспорт CSV, справка по лоту.
- `app/agent*.py`, `app/llm.py`, `app/grounding.py`, `app/intents/` — чат инспектора: локальная модель (Ollama),
  шаблонный режим с классификатором намерений, автопроверка чисел. Подробно — [`LOCAL_LLM.md`](LOCAL_LLM.md).
- `tests/` — pytest: правила, пайплайн, ML-сигнал, API, чат, узбекская латиница.
- `scripts/check_llm.py` — проверка связи с локальной моделью.

Здесь же настройки Python: `requirements.txt`, `pyproject.toml` (пакет `app`), `pytest.ini`, `ruff.toml`,
`.env.example` (скопировать в `backend/.env`).

```bash
cd backend
pip install -r requirements.txt        # зависимости + пакеты bidrig (../ML) и app (.)
pytest -q
ruff check . ../ML
cd ..
uvicorn app.api:app --port 8000        # из корня репозитория: http://127.0.0.1:8000/docs
python -m app.smoke_test
```
