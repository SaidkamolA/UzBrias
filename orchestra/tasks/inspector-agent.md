# Задача inspector-agent: LLM-агент инспектора по реальным закупкам

**Агент:** claude, **effort: medium** — понятная фича на Claude API с инструментами; данные и сценарии уже описаны.

Работай в корне `/Users/drads/UzBrias`. Прочитай `orchestra/CONTEXT_REAL.md`, `Uzbek_BRIAS_Data/README.md`, `Uzbek_BRIAS_Data/HACKATHON_GUIDE.md` (разделы 2–3 — это и есть сценарий агента).
Перед написанием кода загрузи скилл `claude-api` (актуальные ID моделей, tool use, prompt caching) — не пиши ID моделей по памяти.
Ты владеешь: `app/agent.py`, `app/agent_api.py`, `app/agent_cli.py`, `app/agent_eval.py`. В `app/api.py` разрешено только добавить подключение роутера (`app.include_router(...)`, 2–3 строки). НЕ трогай `bidrig/`, `web/`, `tests/`, `artifacts*/`, `Uzbek_BRIAS_Data/`, другие файлы `app/`. Параллельно работают другие агенты над `bidrig/` и `web/`.

## Что сделать
1. `app/agent.py` — агент на Anthropic Python SDK (tool use loop), ключ из `ANTHROPIC_API_KEY` (если нет — понятная ошибка; ключи никуда не вписывать и не создавать). Модель — из скилла, через переменную `BIDRIG_LLM_MODEL`.
   Инструменты (чистый pandas поверх `Uzbek_BRIAS_Data/data/processed/`, STIR/ID — строки):
   - `get_lot(tender_id)` — карточка + заявки + protocol_url/source_url;
   - `find_lots_with_companies(stirs, exact=False, complete_only=True)` — общие лоты пары/группы;
   - `get_company(stir_or_name)` — профиль, регион, история участия и побед;
   - `top_pairs(limit, customer=None)` — частые пары co_bid;
   - `search_lots(region=, category=, customer=, min_price=, max_price=, limit=)`;
   - `get_risk(tender_id | group)` — если существует `artifacts_real/` (появится от другого агента), читать оттуда скор и причины; если нет — вернуть «скор пока недоступен».
2. Системный промпт: роль — помощник инспектора Комитета по конкуренции; отвечает на языке вопроса (ru/uz); каждое число подтверждает строками таблиц и ссылкой на protocol_url/source_url; прямо говорит о пропусках данных; помнит, что скидка 5% — законный предел (не сигнал сам по себе); совпадения — «повод для проверки», не обвинение. Prompt caching для системного промпта и описаний инструментов.
3. `app/agent_api.py` — FastAPI `APIRouter`: `POST /agent/chat` `{messages:[...]}` → `{answer, tool_calls:[{name,input,summary}], sources:[url]}`; потоковый вариант `POST /agent/chat/stream` (SSE) — желательно. Подключи в `app/api.py`.
4. `app/agent_cli.py` — чат в терминале для отладки.
5. `app/agent_eval.py` — набор из 8–10 вопросов с ожидаемыми фактами из HACKATHON_GUIDE (MC-293439: 2 заявки 7 790 000 и 8 200 000, победила 7 790 000; пара встречалась в 5 «чистых» лотах и 12 всего; вопрос о лоте без снимка результатов → агент сообщает об отсутствии данных; вопрос на узбекском). Сначала проверь инструменты без LLM (юнит-проверки фактов), затем, если есть ключ, — прогон с LLM и автоматическая сверка фактов.

## Готово, когда
- Инструменты возвращают верные факты (проверка без LLM проходит).
- Если `ANTHROPIC_API_KEY` есть в окружении — eval с LLM прогнан, результаты в отчёте; если нет — честно напиши, что LLM-часть не проверена, и как запустить.
- `uvicorn app.api:app` поднимается, `/agent/chat` отвечает (или даёт понятную ошибку без ключа).

## Отчёт
Что сделано, как запустить, результаты проверок (факты без LLM и с LLM), примеры диалогов, ограничения.
