# Контекст проекта UzBrias

## Цель
MVP для хакатона **FairTech 2026** (AI Competition & Consumer Protection Challenge, Ташкент, 2–4 декабря 2026,
48 часов, организатор — Комитет по развитию конкуренции и защите прав потребителей РУз).
Трек 01 «AI for Competition», челлендж **AI-10 «Выявление сговора на торгах» (bid rigging)**.

Жюри оценивает: обученную модель + бенчмарк, работающий дашборд/бот, слой объяснимости (XAI),
живое демо, план внедрения в госсистемы, открытый репозиторий с документацией.

Реальные данные организаторы выдадут на месте — поэтому сейчас работаем на **синтетических данных**,
но код должен легко переключиться на реальный CSV (через загрузчик со сменой схемы/маппингом колонок).

## Где код
Корень репозитория: `/Users/drads/UzBrias` (git, ветка main, коммитов пока нет — **не коммитить**, коммиты делает координатор).
Виртуальное окружение: `/Users/drads/UzBrias/.venv` (Python 3.11, создано, пакеты ещё НЕ установлены).
Зависимости — `/Users/drads/UzBrias/requirements.txt`. Папка `orchestra/` — служебная, код туда не класть.

## Структура (контракт между задачами — соблюдать имена)
```
bidrig/                 ядро (задача core-ml, codex)
  __init__.py
  synth.py              генератор синтетики
  io.py                 загрузка CSV + маппинг колонок реальных данных
  features.py           скрининги/признаки на уровне тендера
  graph.py              co-bidding граф, группы-кандидаты в картели
  model.py              обучение, бенчмарк, сохранение
  explain.py            объяснения (SHAP) + человекочитаемые причины на русском
  scoring.py            публичный API ядра (см. ниже)
  pipeline.py           CLI: python -m bidrig.pipeline [--data data/ --out artifacts/]
tests/                  pytest
app/                    интерфейсы (задача app-ui, claude)
  api.py                FastAPI
  dashboard.py          Streamlit
data/                   CSV (synth)
artifacts/              результаты пайплайна
README.md
```

### Данные (`data/`)
- `tenders.csv`: tender_id, procuring_entity, region, category, announce_date, estimated_price, n_bidders, winner_id, winning_bid, is_collusive (0/1, только в синтетике), cartel_id (пусто если нет)
- `bids.csv`: tender_id, bidder_id, bid_amount, is_winner (0/1), submit_time (ISO datetime)
- `companies.csv`: company_id, name, region, registration_date, director, address, phone

### Артефакты (`artifacts/`), которые пишет `python -m bidrig.pipeline`
- `tender_scores.csv`: tender_id, все признаки, risk_score (0..1), risk_level (low|medium|high), top_reasons (строка, причины через " | ")
- `company_scores.csv`: company_id, name, risk_score, n_bids, n_wins, win_rate, group_id (может быть пусто)
- `cartel_groups.json`: список `{group_id, members: [company_id], score, n_shared_tenders, evidence: [строки на русском]}`
- `explanations.json`: `{tender_id: [{feature, value, contribution, text}]}` — топ-5 вкладов
- `metrics.json`: бенчмарк (ROC-AUC, PR-AUC, precision@k, F1, сравнение ML vs правила-скрининги vs IsolationForest)
- `model.joblib`

### Публичный API ядра (`bidrig/scoring.py`)
- `load_artifacts(path="artifacts") -> dict` (ключи: tender_scores, company_scores, cartel_groups, explanations, metrics)
- `score_bids(bids: pd.DataFrame, tenders: pd.DataFrame | None = None, companies: pd.DataFrame | None = None, model_path="artifacts/model.joblib") -> pd.DataFrame` — тот же формат, что tender_scores.csv, плюс колонка `explanation` (list of dict как в explanations.json)

## Правила
- Отвечать и писать UI/отчёты на русском (интерфейс — с возможностью добавить узбекский: тексты в одном словаре).
- Без паролей, без создания аккаунтов, без платежей, не удалять чужие данные, не менять системные настройки.
- Не коммитить и не пушить.
- Ставить пакеты только в `.venv` проекта.
- Обязательно записать отчёт в файл, указанный в задаче.
