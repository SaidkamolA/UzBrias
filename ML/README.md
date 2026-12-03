# ML — оценка риска сговора

- `bidrig/rules.py` — 18 проверок по закону (14 до подписания договора, 4 после): веса, статьи, пороги уровней.
- `bidrig/ml_signal.py`, `bidrig/benchmark.py` — модель ставок (градиентный бустинг на скринингах Imhof/Wallimann,
  обучение на картелях Швейцарии, Японии и Италии, проверка leave-one-country-out, TreeSHAP).
- `bidrig/pipeline.py` — данные → проверки → модель → артефакты для API (`ML/artifacts_synthetic/`).
- `bidrig/sources/` — загрузчики открытых данных площадки; `bidrig/privacy.py` — псевдонимизация.
- `notebooks/eda.ipynb`, `notebooks/charts/` — разведочный анализ.
- `scripts/make_synthetic.py`, `scripts/check_synthetic.py` — генератор и проверка демо-набора.

Model card — [`MODEL_CARD.md`](MODEL_CARD.md).

```bash
python -m bidrig.pipeline              # из корня репозитория: data/synthetic → ML/artifacts_synthetic/
```
