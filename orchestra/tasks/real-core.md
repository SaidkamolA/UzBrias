# Задача real-core: перевести ядро на реальные данные + обучение на бенчмарке

**Агент:** codex, **effort: high** — меняется методология модели и схема данных, важна корректность скринингов.

Работай в корне `/Users/drads/UzBrias`. Сначала прочитай `orchestra/CONTEXT_REAL.md` (реальные данные — главное) и отчёт первого этапа `orchestra/reports/core-ml.md`.
**Важно:** параллельно другие агенты проверяют UI на текущих `artifacts/` — НЕ перезаписывай `artifacts/` и `data/`. Все прогоны делай с `--out artifacts_real` (pipeline должен поддерживать `--out`); финальное переключение сделает координатор.
Ты владеешь `bidrig/`, `tests/`, `artifacts_real/`. НЕ трогай `app/`, `web/`, `README.md`, `Uzbek_BRIAS_Data/`.

## Шаги
1. `bidrig/real.py` — загрузчик `Uzbek_BRIAS_Data` (STIR и ID как строки), нормализация к внутренней схеме, полная подвыборка 120 лотов.
2. `bidrig/benchmark.py` — загрузка трёх стран Mendeley, обучение классификатора коалиций (бустинг + логистическая регрессия как простой бейзлайн + правила-скрининги). Leave-one-country-out и GroupKFold. Сохранить метрики по каждой стране.
3. Реализовать те же скрининги коалиций для узбекских ставок (по определениям из `Code_Imhof_Wallimann.R`): кандидаты — тройки (и отдельно пары) компаний с ≥2–3 совместными полными лотами; min/max/mean/median по их совместным лотам. Применить модель → `coalition_score`. Явно оценить и задокументировать сдвиг распределений (Швейцария/Япония/Италия vs Узбекистан), учесть ценовой потолок скидки (нормировать ставки к предельной цене, не штрафовать «цену на пределе»).
4. Скоринг лота: объединить coalition_score участников, group_repeat, winner_rotation, «прикрывающую» ставку на стартовой цене, rel_distance_vs_history, повтор победителя у заказчика, долю приезжих победителей. Прозрачная формула плюс SHAP/вклады по ML-части, причины на русском со ссылкой на protocol_url.
5. Артефакты — тот же контракт, что в первом этапе, но:
   - в `tender_scores.csv` добавить title, customer_name, region, category, starting_price_uzs, winning_price_uzs, winner_stir, protocol_url, source_url, bid_coverage; лоты без полных заявок помечать `risk_level = "insufficient_data"` (не скорить ценовыми признаками);
   - `company_scores.csv`: company_id = company_stir, name = company_name, region;
   - `cartel_groups.json`: группы с coalition_score, совместными лотами (ID + protocol_url), evidence;
   - `metrics.json`: метрики бенчмарка по странам + честная секция «на узбекских данных меток нет»;
   - `bids_enriched.csv`: ставки с названиями компаний для UI.
6. `python -m bidrig.pipeline` по умолчанию `--source real`, `--source synth` — старый режим.
7. Тесты: пара из MC-293439 в топ-5 групп и все её 5 лотов high/medium; лоты без заявок → insufficient_data; бенчмарк leave-one-country-out ROC-AUC печатается; synth-режим не сломан.

## Готово, когда
`.venv/bin/python -m bidrig.pipeline` и `.venv/bin/pytest -q` проходят; в отчёте — таблица метрик по странам, топ-10 узбекских групп и лотов с причинами, явные ограничения.
