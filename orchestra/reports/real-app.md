# Отчёт real-app (claude): API, Streamlit и README на реальных данных

## Итог
- По умолчанию API и дашборд работают на реальных данных (`artifacts_real/` + `Uzbek_BRIAS_Data/data/processed/`).
  Синтетика включается через `BIDRIG_SOURCE=synth`.
- `.venv/bin/python -m app.smoke_test --all` — **зелёный в обоих режимах** (real: 50 проверок, synth: 30).
- `.venv/bin/pytest -q` — **12 passed**.
- Живой Streamlit проверен в обоих режимах: в логах 0 ошибок и трейсбеков. Страницы сняты скриншотами через headless Chrome (CDP) и просмотрены.

## Что изменено (только мои файлы)
| Файл | Изменения |
|---|---|
| `app/data.py` | `source()` (real/synth), пути по умолчанию зависят от режима; `BIDRIG_ARTIFACTS`/`BIDRIG_DATA` по-прежнему переопределяют. Реальные заявки берутся из `bids_enriched.csv`, флаги True/False → 0/1. ИНН и номера лотов читаются строками. `risk_level` NaN → `insufficient_data`. Сортировка: балл ↓, затем ID; лоты без балла в конце. В `Store` добавлены `source`, `is_real`, `scored`, `coverage`, `company_groups()`, `shared_tenders()`. `_coverage()` считает охват по processed-таблицам и разбирает таблицу из `evidence/coverage.md`. Новые утилиты `strip_urls`/`first_url` |
| `app/api.py` | Изменения аддитивные (список ниже). Роутер агента подключён, как раньше |
| `app/dashboard.py` | Все страницы работают на реальных данных, добавлена страница «Агент инспектора». Подробности ниже |
| `app/i18n.py` | Около 90 новых ключей ru. В `TEXTS["uz"]` переведено ~120 ключевых элементов: навигация, KPI, охват, очередь, карточка лота, группы, агент. Появился переключатель RU/UZ. Добавлены `FEATURE_LABELS` для реальных сигналов, `FEATURE_LABELS_UZ`, `AGENT_EXAMPLES`. Слова «скор/тендер» в ключевых подписях заменены на «балл/лот» |
| `app/smoke_test.py` | Общие проверки, отдельные проверки real и synth, флаг `--all` (оба режима в подпроцессах). Добавлен `__test__ = False`, чтобы pytest не собирал скрипт |
| `README.md` | Переписаны разделы «Решение», «Данные», «Метрики», «Запуск», «Дашборд», «Демо-сценарий» (MC-293439 → G0001 → протокол → агент), «Как подключить новые выгрузки», «Ограничения и этика» — по отчёту real-core. Синтетика описана как режим для тестов |
| `.streamlit/config.toml` | без изменений |

### Дашборд
- **Обзор.** Первым экраном — охват данных: 4 KPI (5 448 лотов / 120 с полными заявками, 2,2 % / 871 заявка и 104 компании / очередь 12 = 5 high + 7 medium). Под ними честная плашка и раскрывающаяся таблица из coverage.md. Дальше очередь проверки (high/medium) со ссылкой «PDF ↗» на протокол и пояснение о законном пределе скидки: 115 из 120 лотов, со ссылкой на LexUZ. Внизу распределение баллов, уровни (log-шкала, чтобы 5 high были видны рядом с 5 328 «нет данных») и оценённые лоты по регионам.
- **Лоты.** По умолчанию фильтр high+medium. «Нет данных» показывается только при явном выборе. Поиск по ID, названию и заказчику. Прямая ссылка `?page=page_tenders&tender=MC-293439`.
  - Карточка лота: название, кнопки «📄 Открыть протокол (PDF)» и «🔗 Карточка лота на портале», группа-кандидат.
  - Причины показаны без URL в тексте, со ссылкой «[Протокол]». График «Вклад сигналов в балл (прозрачная формула)».
  - Заявки: стартовая цена — пунктиром, ставка на старте — оранжевым с подписью «= стартовая цена». Таблица с колонками «Резерв», «Дисквалифицирован», «Ставка = старт», «Скидка».
  - Для `insufficient_data` выводится предупреждение.
- **Группы.** Переключатели «Все / Пары / Тройки» и «Показать группы с нулевым баллом».
  - «Карта групп с положительным баллом»: компоненты связности расположены рядом, узлы — коды C001…, у групп подписи «G0001 · 0.85», G0001 выделена красным.
  - G0001 выбрана первой. Для выбранной группы: граф соучастия, компоненты балла, доказательства со ссылками на протоколы, участники, таблица 12 совместных лотов (флажки «Старт + победа» / «Только эта группа», победитель, PDF, ссылка на портал) и ротация побед.
- **Компания.** Адрес и источник адреса, предупреждение «реквизиты не подтверждены в ЕГРПО», группы компании с баллом > 0, история заявок со ссылками на протоколы. Исправлено отображение названий с обратной кавычкой (`YO`L`): раньше Markdown превращал их в код.
- **Проверить свои данные.** В реальном режиме «Демо-пример» пересчитывает 12 лотов очереди через реальную модель: 5 high.
- **Качество модели (real).**
  - KPI macro по методам. Таблица LOCO по странам × методам, график AP по странам с отметкой доли положительных. GroupKFold с причиной «нет оценки» для Италии.
  - Блок «Узбекистан: меток нет»; «Почему ML-часть мала» с таблицей сдвига распределений (медианный CV, KS ≈ 0,998); «Балл лота — прозрачная формула» с весами и порогами.
  - Синтетический режим показывает старую страницу.
- **Агент инспектора.** Без `ANTHROPIC_API_KEY` страница выводит понятное сообщение, список примеров и блок «Справка без LLM». В нём можно запустить любой инструмент агента (`get_lot`, `find_lots_with_companies`, `get_risk`, …) с готовыми аргументами. С ключом работает чат (`st.chat_input`) с кнопками-примерами: ответ приходит потоком через `agent.chat_stream`, вызовы инструментов видны в `st.status`, внизу список источников.

## Изменения формата API (для фронтенда `web/`) — всё аддитивно
Старые поля не удалялись и не переименовывались. Одно изменение содержимого: в `top_reasons` строки теперь **без URL в конце**. Раньше реальные причины заканчивались ссылкой на протокол; теперь ссылка отдаётся отдельно (`protocol_url`, `reasons[].url`).

- `GET /health`: новые поля `source` (`real`|`synth`) и `n_scored`.
- **Новый** `GET /coverage`:
  - числа: `n_catalog` 5448, `n_catalog_2026`, `n_reference_2024`, `n_complete_bids` 120, `complete_share`, `n_no_result_snapshot`, `n_scored`, `n_insufficient_data` 5328, `risk_levels`, `n_bids` 871, `n_bids_complete_2026` 867, `n_companies` 104, `n_companies_registry_verified` 0, `n_company_pairs` 491;
  - группы: `n_groups`, `n_groups_positive` 9, `groups_by_type`;
  - скидка: `discount_lots`, `discount_5pct` 115, `discount_at_legal_limit` 119, `single_bidder_lots` 166;
  - даты и суммы: `published_range_catalog`, `published_range_complete`, `starting_price_sum_2026_uzs`;
  - пояснения: `legal_discount_note`, `legal_discount_url`, `labels_available`=false, `note`, `coverage_doc`, `coverage_table` [{metric, value}].
  - В synth-режиме отдаётся урезанный вариант.
- `GET /tenders`:
  - новые параметры: `include_insufficient` (по умолчанию false — `insufficient_data` скрыт), `risk_level=insufficient_data`, `q` (поиск по ID, номеру лота, названию, заказчику);
  - новое поле ответа `hidden_insufficient` (сколько скрыто);
  - новые поля элемента: `lot_number`, `title`, `customer_name`, `customer_stir`, `published_date`, `award_date`, `starting_price_uzs`, `winning_price_uzs`, `winner_stir`, `winner_name`, `bid_coverage`, `cohort`, `coalition_group_id`, `protocol_url`, `source_url`;
  - `risk_score` теперь может быть `null` (только у `insufficient_data`).
- `GET /tenders/{id}`:
  - новые поля верхнего уровня: `reasons` [{text, url}], `title`, `customer_name`, `starting_price_uzs`, `protocol_url`, `source_url`, `winner_name`, `group` ({group_id, type, members, member_names, score, n_shared_tenders, cover_lots, components, evidence без URL}), `insufficient_data` (bool);
  - в `bids[]`: `bidder_name`, `is_start_price` (|ставка − старт| ≤ 0,01 сум), `discount_from_start`, плюс исходные колонки `bids_enriched.csv` (`company_stir`, `is_reserve`, `is_disqualified`, `submitted_date`, `protocol_url`, `bid_to_floor`, …);
  - в `explanation[]`: `text_plain` (текст без URL); поля `protocol_url`/`source_url` уже были в артефакте.
- `GET /companies/{id}`: новое поле `groups` — все группы компании с баллом > 0. В истории появились `title`, `protocol_url` и другие колонки заявок.
- `GET /groups`:
  - формат по-прежнему список;
  - **по умолчанию только группы с баллом > 0** (сейчас 9), по убыванию балла, G0001 первая;
  - новые параметры: `include_zero`, `type` (pair|triple), `limit` (200), `offset`; `min_score` остался;
  - новые поля: `rank`, `members_info` [{company_id, name, region}], `evidence_plain`;
  - `shared_tenders[]` обогащён полями `title`, `customer_name`, `announce_date`, `starting_price_uzs`, `winning_bid`, `winner_id`, `winner_name`, `n_bidders`, `risk_score`, `risk_level` (исходные `protocol_url`, `source_url`, `directed_cover`, `exact_field` сохранены);
  - остальные поля ядра (`type`, `components`, `cover_lots`, `screens`, `ml`, …) отдаются как есть.
- **Новый** `GET /groups/{group_id}` — то же, что элемент `/groups`, или 404.
- `GET /metrics`: исходный JSON плюс `benchmark_by_country` и `group_kfold_by_country` (плоские строки: country, country_ru, method, method_ru, n_test, positives, prevalence, status, reason, roc_auc, pr_auc, precision_at_50, precision_at_100, f1), `uzbekistan` (с гарантированными `labels_available: false` и `note`), `uzbekistan_ml_note`.
- `POST /score`:
  - принимает колонки `tender_id, bidder_id, bid_amount` или `tender_id, company_stir, bid_price_uzs`;
  - в реальном режиме CSV читается строками, пропущенные флаги `is_*` считаются false;
  - в `by_level` может быть `insufficient_data`.
- `GET /` дополнительно отдаёт `source`.

## Что проверено
- `env -u ANTHROPIC_API_KEY .venv/bin/python -m app.smoke_test --all` → «Оба режима: всё OK».
  - Real, API:
    - `/health`, `/metrics`, `/coverage`, `/tenders` (фильтры, 404), `/companies`, `/groups`, `/groups/G0001`, `/openapi.json`;
    - insufficient_data скрыт: 120 лотов в выдаче, 5 328 скрыто; при `include_insufficient` — 5 448;
    - 5 high-лотов = ровно MC-291884/293433/293435/293439/293441; у них есть title, customer_name и protocol_url;
    - MC-293439: 2 заявки, «DIZAYN MUSO» с `is_start_price`, протокол, группа G0001;
    - G0001 первая, у неё 12 совместных лотов со ссылками, 5 демо-лотов отмечены `directed_cover`; в группах есть и пары, и тройки;
    - метрики по 3 странам, `labels_available=false`;
    - `/score` в JSON и CSV на реальной модели → 5 high.
  - Real, дашборд:
    - 7 страниц без исключений; на обзоре есть «120», «5 448» и «№ 46»; G0001 выбрана первой;
    - агент без ключа: сообщение есть, `get_lot` выполняется;
    - сценарии: фильтр + карточка, прямая ссылка на MC-293439, лот с insufficient_data, выбор группы, тройки с нулевым баллом, поиск компании, демо-скоринг (12 лотов, 5 high), переключение на UZ.
  - Synth: прежние проверки API и `/score`, все 7 страниц, интерактив, UZ.
- `.venv/bin/pytest -q` → 12 passed.
- Живой `streamlit run` в обоих режимах (порты 8599 и 8598): открыты все страницы, включая `tender=MC-293439` и `MC-303297` (insufficient), в логах 0 error/traceback. Скриншоты просмотрены, по ним исправлено:
  - разбросанная карта групп;
  - названия с обратной кавычкой, отображавшиеся как код;
  - урезанная очередь;
  - «None» в таблице Италии;
  - бесполезные кнопки-примеры без ключа.
- Серверы после проверки остановлены. Чужие процессы (uvicorn на :8000, streamlit на :8501) не трогал.

## Ограничения / что не сделано
- **Uvicorn на порту 8000** запустил не я. Если он без `--reload`, на нём всё ещё старый код API: новые поля и `/coverage` появятся после перезапуска. Его владелец — координатор или агент web.
- Чат агента с настоящей LLM не проверялся: в окружении нет `ANTHROPIC_API_KEY`. Проверены ветка «без ключа» и инструменты. Ветка с ключом написана по контракту `agent.chat_stream` (события text/tool_call/done).
- Узбекский перевод покрывает ключевые элементы, а не все ~250 ключей; остальные тексты показываются по-русски (fallback). Перевод мой, без носителя языка — перед показом жюри стоит дать вычитать.
- Тексты причин и доказательств из артефактов ядра есть только на русском.
- Названия компаний в таблицах и графах деталей показываются полностью; коды C001… используются только на карте групп для слайдов.
- В README метрики записаны текущим снимком `artifacts_real/metrics.json`, блок `<!-- METRICS:START/END -->`. При пересчёте ядра числа нужно обновить.

## Что делать дальше
1. Перезапустить API на :8000 (`uvicorn app.api:app --reload`), чтобы web получил новые поля и `/coverage`. Сообщить агенту web о списке изменений выше, прежде всего о `top_reasons` без URL и `/groups` по умолчанию только с баллом > 0.
2. Задать `ANTHROPIC_API_KEY` и прогнать чат на странице «Агент инспектора» и `python -m app.agent_eval`.
3. Дать носителю языка вычитать `TEXTS["uz"]` и при желании дополнить остальные ключи.
4. Демо: `streamlit run app/dashboard.py` → Обзор → `?page=page_tenders&tender=MC-293439` → «Открыть протокол» → `?page=page_groups` (G0001) → «Агент инспектора».
