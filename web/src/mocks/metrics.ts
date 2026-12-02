/** Снимок /metrics реального API (artifacts_real/metrics.json, сокращён: без фолдов, 6 признаков сдвига). */
import type { Metrics } from '@/api/types'

export const metrics: Metrics = {
 "best_model": "logistic_regression",
 "selection_metric": "macro_LOCO_average_precision",
 "deployment_model": "gradient_boosting",
 "deployment_rationale": "Бустинг фиксирован для переноса и объяснений TreeSHAP.",
 "models": {
  "gradient_boosting": {
   "roc_auc": 0.7573,
   "pr_auc": 0.4353,
   "f1": 0.2105,
   "precision_at_50": 0.48,
   "precision_at_100": 0.5133
  },
  "logistic_regression": {
   "roc_auc": 0.7591,
   "pr_auc": 0.4665,
   "f1": 0.2593,
   "precision_at_50": 0.6,
   "precision_at_100": 0.5233
  },
  "rule_based": {
   "roc_auc": 0.7302,
   "pr_auc": 0.4044,
   "f1": 0.5338,
   "precision_at_50": 0.4673,
   "precision_at_100": 0.4673
  }
 },
 "aggregation": "unweighted_LOCO_country_macro",
 "leave_one_country_out": {
  "Switzerland": {
   "n_test": 1542,
   "positives": 896,
   "prevalence": 0.5811,
   "models": {
    "gradient_boosting": {
     "roc_auc": 0.7726,
     "pr_auc": 0.8001,
     "f1": 0.1223,
     "precision_at_50": 0.84,
     "precision_at_100": 0.87
    },
    "logistic_regression": {
     "roc_auc": 0.786,
     "pr_auc": 0.813,
     "f1": 0.0393,
     "precision_at_50": 0.92,
     "precision_at_100": 0.88
    },
    "rule_based": {
     "roc_auc": 0.7523,
     "pr_auc": 0.7405,
     "f1": 0.8085,
     "precision_at_50": 0.7573,
     "precision_at_100": 0.7573
    }
   },
   "n_train": 22251,
   "train_countries": [
    "Italy",
    "Japan"
   ]
  },
  "Japan": {
   "n_test": 2000,
   "positives": 207,
   "prevalence": 0.1035,
   "models": {
    "gradient_boosting": {
     "roc_auc": 0.6914,
     "pr_auc": 0.1486,
     "f1": 0.2401,
     "precision_at_50": 0.0,
     "precision_at_100": 0.04
    },
    "logistic_regression": {
     "roc_auc": 0.7467,
     "pr_auc": 0.1897,
     "f1": 0.2787,
     "precision_at_50": 0.14,
     "precision_at_100": 0.09
    },
    "rule_based": {
     "roc_auc": 0.6425,
     "pr_auc": 0.1416,
     "f1": 0.2512,
     "precision_at_50": 0.1494,
     "precision_at_100": 0.1494
    }
   },
   "n_train": 21793,
   "train_countries": [
    "Italy",
    "Switzerland"
   ]
  },
  "Italy": {
   "n_test": 20251,
   "positives": 1474,
   "prevalence": 0.0728,
   "models": {
    "gradient_boosting": {
     "roc_auc": 0.808,
     "pr_auc": 0.3572,
     "f1": 0.2691,
     "precision_at_50": 0.6,
     "precision_at_100": 0.63
    },
    "logistic_regression": {
     "roc_auc": 0.7447,
     "pr_auc": 0.3968,
     "f1": 0.4599,
     "precision_at_50": 0.74,
     "precision_at_100": 0.6
    },
    "rule_based": {
     "roc_auc": 0.7959,
     "pr_auc": 0.3311,
     "f1": 0.5417,
     "precision_at_50": 0.4952,
     "precision_at_100": 0.4952
    }
   },
   "n_train": 3542,
   "train_countries": [
    "Japan",
    "Switzerland"
   ]
  }
 },
 "group_kfold": {
  "Switzerland": {
   "status": "evaluated",
   "n_test": 147,
   "positives": 91,
   "prevalence": 0.619,
   "models": {
    "gradient_boosting": {
     "roc_auc": 0.9636,
     "pr_auc": 0.9598,
     "f1": 0.9622,
     "precision_at_50": 0.957,
     "precision_at_100": 0.91
    },
    "logistic_regression": {
     "roc_auc": 0.9898,
     "pr_auc": 0.9939,
     "f1": 0.9727,
     "precision_at_50": 1.0,
     "precision_at_100": 0.89
    },
    "rule_based": {
     "roc_auc": 0.8481,
     "pr_auc": 0.8467,
     "f1": 0.8681,
     "precision_at_50": 0.8681,
     "precision_at_100": 0.8184
    }
   }
  },
  "Japan": {
   "status": "evaluated",
   "n_test": 522,
   "positives": 41,
   "prevalence": 0.0785,
   "models": {
    "gradient_boosting": {
     "roc_auc": 0.8876,
     "pr_auc": 0.6769,
     "f1": 0.4727,
     "precision_at_50": 0.56,
     "precision_at_100": 0.33
    },
    "logistic_regression": {
     "roc_auc": 0.713,
     "pr_auc": 0.2176,
     "f1": 0.1702,
     "precision_at_50": 0.18,
     "precision_at_100": 0.13
    },
    "rule_based": {
     "roc_auc": 0.657,
     "pr_auc": 0.1119,
     "f1": 0.205,
     "precision_at_50": 0.1174,
     "precision_at_100": 0.1174
    }
   }
  },
  "Italy": {
   "status": "unavailable",
   "n_test": 0,
   "models": null,
   "reason": "Состав фирм не опубликован. В Италии все конкурентные строки имеют idfirm_=0."
  }
 },
 "seed": 2026,
 "features": [
  "min3cvbid",
  "max3cvbid",
  "mean3cvbid",
  "median3cvbid",
  "min3skew1",
  "max3skew1",
  "mean3skew1",
  "median3skew1",
  "min3RD1",
  "max3RD1",
  "mean3RD1",
  "median3RD1",
  "min3RDnorm",
  "max3RDnorm",
  "mean3RDnorm",
  "median3RDnorm",
  "min3RDalter",
  "max3RDalter",
  "mean3RDalter",
  "median3RDalter",
  "min3Diffperc",
  "max3Diffperc",
  "mean3Diffperc",
  "median3Diffperc",
  "min3Spread",
  "max3Spread",
  "mean3Spread",
  "median3Spread",
  "min3Kolmo_stat",
  "max3Kolmo_stat",
  "mean3Kolmo_stat",
  "median3Kolmo_stat"
 ],
 "group_kfold_method": "Два фолда по фирмам. Смешанные тройки и непрозрачные ID исключены.",
 "source": "https://data.mendeley.com/datasets/x8jwmbcpgn/1",
 "label": "cartelperiod",
 "unit": "three-firm coalition in a period",
 "distribution_shift": {
  "Italy": {
   "median3cvbid": {
    "reference_median": 25.9658,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   },
   "mean3cvbid": {
    "reference_median": 30.4201,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9948
   },
   "median3skew1": {
    "reference_median": -0.4572,
    "uz_n": 280,
    "uz_median": 1.7321,
    "ks": 0.9929
   },
   "median3RDnorm": {
    "reference_median": 1.157,
    "uz_n": 280,
    "uz_median": 0.0,
    "ks": 0.9929
   },
   "median3Kolmo_stat": {
    "reference_median": 4.0989,
    "uz_n": 280,
    "uz_median": 6085280.0374,
    "ks": 0.9593
   },
   "median3Spread": {
    "reference_median": 0.6599,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   }
  },
  "Japan": {
   "median3cvbid": {
    "reference_median": 1.7151,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   },
   "mean3cvbid": {
    "reference_median": 3.2778,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9624
   },
   "median3skew1": {
    "reference_median": -0.0685,
    "uz_n": 280,
    "uz_median": 1.7321,
    "ks": 0.9929
   },
   "median3RDnorm": {
    "reference_median": 1.0354,
    "uz_n": 280,
    "uz_median": 0.0,
    "ks": 0.9929
   },
   "median3Kolmo_stat": {
    "reference_median": 69.6609,
    "uz_n": 280,
    "uz_median": 6085280.0374,
    "ks": 0.8286
   },
   "median3Spread": {
    "reference_median": 0.0317,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   }
  },
  "Switzerland": {
   "median3cvbid": {
    "reference_median": 4.1133,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   },
   "mean3cvbid": {
    "reference_median": 4.872,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   },
   "median3skew1": {
    "reference_median": 0.0218,
    "uz_n": 280,
    "uz_median": 1.7321,
    "ks": 0.9929
   },
   "median3RDnorm": {
    "reference_median": 0.9927,
    "uz_n": 280,
    "uz_median": 0.0,
    "ks": 0.9929
   },
   "median3Kolmo_stat": {
    "reference_median": 24.7266,
    "uz_n": 280,
    "uz_median": 6085280.0374,
    "ks": 0.8458
   },
   "median3Spread": {
    "reference_median": 0.0818,
    "uz_n": 1270,
    "uz_median": 0.0,
    "ks": 0.9976
   }
  }
 },
 "uzbekistan": {
  "labels_available": false,
  "performance": null,
  "note": "На узбекских данных меток сговора нет. Балл задаёт очередь проверки.",
  "n_catalog": 5448,
  "n_scored": 120,
  "risk_levels": {
   "insufficient_data": 5328,
   "low": 108,
   "medium": 7,
   "high": 5
  },
  "n_bids": 871,
  "groups_by_type": {
   "pair": 481,
   "triple": 1270
  },
  "ml_triples": 3,
  "mode": "retrospective",
  "weights": {
   "coalition_score": 0.44,
   "cover_at_start": 0.18,
   "group_repeat": 0.12,
   "winner_rotation": 0.08,
   "rel_distance_vs_history": 0.07,
   "winner_customer_repeat": 0.08,
   "outside_winner_share": 0.03
  },
  "thresholds": {
   "medium": 0.3,
   "high": 0.6
  }
 },
 "benchmark_by_country": [
  {
   "country": "Switzerland",
   "country_ru": "Швейцария",
   "n_test": 1542,
   "positives": 896,
   "prevalence": 0.5811,
   "status": "evaluated",
   "reason": null,
   "method": "gradient_boosting",
   "method_ru": "Бустинг",
   "roc_auc": 0.7726,
   "pr_auc": 0.8001,
   "f1": 0.1223,
   "precision_at_50": 0.84,
   "precision_at_100": 0.87
  },
  {
   "country": "Switzerland",
   "country_ru": "Швейцария",
   "n_test": 1542,
   "positives": 896,
   "prevalence": 0.5811,
   "status": "evaluated",
   "reason": null,
   "method": "logistic_regression",
   "method_ru": "Логистическая регрессия",
   "roc_auc": 0.786,
   "pr_auc": 0.813,
   "f1": 0.0393,
   "precision_at_50": 0.92,
   "precision_at_100": 0.88
  },
  {
   "country": "Switzerland",
   "country_ru": "Швейцария",
   "n_test": 1542,
   "positives": 896,
   "prevalence": 0.5811,
   "status": "evaluated",
   "reason": null,
   "method": "rule_based",
   "method_ru": "Правила",
   "roc_auc": 0.7523,
   "pr_auc": 0.7405,
   "f1": 0.8085,
   "precision_at_50": 0.7573,
   "precision_at_100": 0.7573
  },
  {
   "country": "Japan",
   "country_ru": "Япония",
   "n_test": 2000,
   "positives": 207,
   "prevalence": 0.1035,
   "status": "evaluated",
   "reason": null,
   "method": "gradient_boosting",
   "method_ru": "Бустинг",
   "roc_auc": 0.6914,
   "pr_auc": 0.1486,
   "f1": 0.2401,
   "precision_at_50": 0.0,
   "precision_at_100": 0.04
  },
  {
   "country": "Japan",
   "country_ru": "Япония",
   "n_test": 2000,
   "positives": 207,
   "prevalence": 0.1035,
   "status": "evaluated",
   "reason": null,
   "method": "logistic_regression",
   "method_ru": "Логистическая регрессия",
   "roc_auc": 0.7467,
   "pr_auc": 0.1897,
   "f1": 0.2787,
   "precision_at_50": 0.14,
   "precision_at_100": 0.09
  },
  {
   "country": "Japan",
   "country_ru": "Япония",
   "n_test": 2000,
   "positives": 207,
   "prevalence": 0.1035,
   "status": "evaluated",
   "reason": null,
   "method": "rule_based",
   "method_ru": "Правила",
   "roc_auc": 0.6425,
   "pr_auc": 0.1416,
   "f1": 0.2512,
   "precision_at_50": 0.1494,
   "precision_at_100": 0.1494
  },
  {
   "country": "Italy",
   "country_ru": "Италия",
   "n_test": 20251,
   "positives": 1474,
   "prevalence": 0.0728,
   "status": "evaluated",
   "reason": null,
   "method": "gradient_boosting",
   "method_ru": "Бустинг",
   "roc_auc": 0.808,
   "pr_auc": 0.3572,
   "f1": 0.2691,
   "precision_at_50": 0.6,
   "precision_at_100": 0.63
  },
  {
   "country": "Italy",
   "country_ru": "Италия",
   "n_test": 20251,
   "positives": 1474,
   "prevalence": 0.0728,
   "status": "evaluated",
   "reason": null,
   "method": "logistic_regression",
   "method_ru": "Логистическая регрессия",
   "roc_auc": 0.7447,
   "pr_auc": 0.3968,
   "f1": 0.4599,
   "precision_at_50": 0.74,
   "precision_at_100": 0.6
  },
  {
   "country": "Italy",
   "country_ru": "Италия",
   "n_test": 20251,
   "positives": 1474,
   "prevalence": 0.0728,
   "status": "evaluated",
   "reason": null,
   "method": "rule_based",
   "method_ru": "Правила",
   "roc_auc": 0.7959,
   "pr_auc": 0.3311,
   "f1": 0.5417,
   "precision_at_50": 0.4952,
   "precision_at_100": 0.4952
  }
 ],
 "group_kfold_by_country": [
  {
   "country": "Switzerland",
   "country_ru": "Швейцария",
   "n_test": 147,
   "positives": 91,
   "prevalence": 0.619,
   "status": "evaluated",
   "reason": null,
   "method": "gradient_boosting",
   "method_ru": "Бустинг",
   "roc_auc": 0.9636,
   "pr_auc": 0.9598,
   "f1": 0.9622,
   "precision_at_50": 0.957,
   "precision_at_100": 0.91
  },
  {
   "country": "Switzerland",
   "country_ru": "Швейцария",
   "n_test": 147,
   "positives": 91,
   "prevalence": 0.619,
   "status": "evaluated",
   "reason": null,
   "method": "logistic_regression",
   "method_ru": "Логистическая регрессия",
   "roc_auc": 0.9898,
   "pr_auc": 0.9939,
   "f1": 0.9727,
   "precision_at_50": 1.0,
   "precision_at_100": 0.89
  },
  {
   "country": "Switzerland",
   "country_ru": "Швейцария",
   "n_test": 147,
   "positives": 91,
   "prevalence": 0.619,
   "status": "evaluated",
   "reason": null,
   "method": "rule_based",
   "method_ru": "Правила",
   "roc_auc": 0.8481,
   "pr_auc": 0.8467,
   "f1": 0.8681,
   "precision_at_50": 0.8681,
   "precision_at_100": 0.8184
  },
  {
   "country": "Japan",
   "country_ru": "Япония",
   "n_test": 522,
   "positives": 41,
   "prevalence": 0.0785,
   "status": "evaluated",
   "reason": null,
   "method": "gradient_boosting",
   "method_ru": "Бустинг",
   "roc_auc": 0.8876,
   "pr_auc": 0.6769,
   "f1": 0.4727,
   "precision_at_50": 0.56,
   "precision_at_100": 0.33
  },
  {
   "country": "Japan",
   "country_ru": "Япония",
   "n_test": 522,
   "positives": 41,
   "prevalence": 0.0785,
   "status": "evaluated",
   "reason": null,
   "method": "logistic_regression",
   "method_ru": "Логистическая регрессия",
   "roc_auc": 0.713,
   "pr_auc": 0.2176,
   "f1": 0.1702,
   "precision_at_50": 0.18,
   "precision_at_100": 0.13
  },
  {
   "country": "Japan",
   "country_ru": "Япония",
   "n_test": 522,
   "positives": 41,
   "prevalence": 0.0785,
   "status": "evaluated",
   "reason": null,
   "method": "rule_based",
   "method_ru": "Правила",
   "roc_auc": 0.657,
   "pr_auc": 0.1119,
   "f1": 0.205,
   "precision_at_50": 0.1174,
   "precision_at_100": 0.1174
  },
  {
   "country": "Italy",
   "country_ru": "Италия",
   "n_test": 0,
   "positives": null,
   "prevalence": null,
   "status": "unavailable",
   "reason": "Состав фирм не опубликован. В Италии все конкурентные строки имеют idfirm_=0.",
   "method": null,
   "method_ru": null
  }
 ],
 "uzbekistan_ml_note": "ML-часть в узбекском балле мала (вес 0,15 только у групп с информативными лотами): цены почти всех заявок стоят на законном пределе скидки или на стартовой цене, поэтому ценовые скрининги Imhof/Wallimann вырождены (медианный CV = 0), а информативных лотов (≥3) достаточно лишь у трёх троек. Модель переносится с Швейцарии/Японии/Италии, но распределения признаков сильно сдвинуты (KS ≈ 1). Поэтому узбекский балл — прозрачная формула из наблюдаемых ролей: ставка на стартовой цене у проигравшего, повтор состава у заказчика, один и тот же победитель; каждый вклад виден в карточке лота."
}
