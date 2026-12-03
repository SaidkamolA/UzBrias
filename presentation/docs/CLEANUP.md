# Уборка репозитория (ветка `feature/cleanup-redesign`)

Все изменения сделаны через git (`git mv` / `git rm`), их можно откатить по коммитам ветки.

| Файл / папка | Действие | Причина |
|---|---|---|
| `backend/app/agent.py`, `backend/app/agent_api.py`, `backend/app/agent_cli.py`, `backend/app/agent_eval.py` | удалено | Решение команды: чат-агента нет. «Объяснить лот» теперь шаблон из `rules.py` (`backend/app/explain.py`). |
| `backend/tests/test_agent_local.py`, `frontend/src/pages/agent.tsx`, `frontend/src/lib/markdown.tsx` | удалено | Тесты и страница чата. Маршрут, пункт меню, функции и ключи `agent.*` убраны из `frontend/src`. |
| `LOCAL_LLM.md`, `anthropic` в requirements, LLM-переменные в `.env.example` | не найдено | Уже отсутствовали в снимке `6ca8c24`. |
| `orchestra/` | не найдено | Уже удалена из git; правила `orchestra/*` убраны из `.gitignore`. |
| `backend/app/dashboard.py` (Streamlit) | не найдено | Уже удалён; основной интерфейс — React (`frontend/`). |
| `artifacts/`, `artifacts_real/`, `artifacts_synthetic/`, `*.joblib` | в `.gitignore` | Выходы пайплайна не хранятся в git, собираются `python -m bidrig.pipeline`. Папки `artifacts_real/` в git и на диске нет — удалять было нечего; команду о деплое стоит предупредить, что её нужно собрать. |
| `data/synthetic/` | оставлено | Демо-набор (все данные выдуманы, `is_synthetic = true`) — источник по умолчанию для API, сайта и тестов. |
| `data/Uzbek_BRIAS_Data/eda.ipynb` | перенесено → `ML/notebooks/eda.ipynb` | Исследования отдельно от данных. Путь к данным в ноутбуке исправлен на `../Uzbek_BRIAS_Data/data/processed`. |
| `data/Uzbek_BRIAS_Data/charts/` | перенесено → `ML/notebooks/charts/` | Графики — выход ноутбука; ссылки в `data/Uzbek_BRIAS_Data/README.md` и `HACKATHON_GUIDE.md` обновлены. |
| `data/Uzbek_BRIAS_Data/data/raw/benchmark/*.csv` (≈12 МБ) | оставлено | Без них не обучается модель ставок (`ML/bidrig/benchmark.py`, метрики страницы «Как работает UzBrias»). Источник и хеши — `SOURCE.md`, `evidence/mendeley_files.csv`. |
| `data/Uzbek_BRIAS_Data/evidence/` | оставлено | Журнал сбора и хеши источников; названий фирм нет (только номера лотов и ссылки). |
| `ML/bidrig/` | оставлено | По ТЗ не трогаем; добавлен только `ML/bidrig/ml_signal.py` (ML-сигнал лота) и подключение его в балл. |
| `.pytest_cache/`, `__pycache__/`, `*.pyc`, `.DS_Store`, `.ruff_cache/`, `node_modules/`, `frontend/dist/` | в `.gitignore` | В git их не было; правила дополнены. |
| `.claude/launch.json` | изменено | Путь `/Users/drads/...` работал только на одном Mac; теперь `python -m uvicorn`. |
| `requirements.txt` | изменено | Версии закреплены (`==`), добавлены явные `scipy`, `threadpoolctl`, `ruff`. |
| `ruff.toml` | добавлено | Единые правила линтера (E, F, W, B); исключения задокументированы в файле. |
| `docs/` | добавлено | `CLEANUP.md`, `MODEL_CARD.md` (генерируется `python -m app.methodology`), `screenshots/` (до/после). |
| `frontend/src/pages/score.tsx`, `lib/uzscore.ts`, `api/use-uzscore.ts`, `components/app/uzscore.tsx` | удалено | Веб пересчитывал «UzBrias Score» сам, дублируя `rules.py`. Теперь все баллы только из API; `POST /score` в API остался. |
| `frontend/src/pages/methodology.tsx` | заменено → `pages/how.tsx` | Страница «Как работает UzBrias» на данных `GET /methodology`. |
| `frontend/src/lib/alphabet.ts` | удалено | Переводил узбекский текст в «новую латиницу» (ş, ç, ó, ǵ). Теперь sh, ch, o‘, g‘; проверка — `frontend/scripts/check-uz.mjs` и `backend/tests/test_i18n_uz.py`. |
| `frontend/src/lib/theme.tsx`, тёмная тема по умолчанию от системы | удалено | Интерфейс всегда светлый (госстиль); токены тёмной темы оставлены в CSS. |
| `frontend/src/components/app/{viz,motion,kpi,data-table,…}.tsx`, `layout/search.tsx` | удалено / заменено | Градиенты, анимации и карточки заменены строгим набором `components/app/kit.tsx`. |

## Итоговая структура

В корне — только пять папок проекта и служебные файлы (`README.md`, `.gitignore`, `.github/`).

```
backend/                API (FastAPI) app/, чат инспектора, tests/, scripts/check_llm.py, LOCAL_LLM.md;
                        настройки Python: requirements.txt, pyproject.toml, pytest.ini, ruff.toml, .env.example
frontend/               веб-интерфейс (React + Vite), ru и uz
ML/                     bidrig/ — правила, признаки, модели, пайплайн, загрузчики открытых данных;
                        notebooks/ (EDA), scripts/ (генератор и проверка синтетики), MODEL_CARD.md;
                        artifacts*/ — выходы пайплайна (не в git)
data/                   synthetic/ — демо-набор (выдуманные данные); Uzbek_BRIAS_Data/ — открытый бенчмарк
                        картелей и журнал источников; скачанное — вне git
presentation/           screenshots/ — экраны ru и uz; docs/ — план, журнал работ, этот файл
```
