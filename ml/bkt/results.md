# BKT: результаты

Кросс-валидация по студентам, 5 фолдов; pyBKT `Model(seed=42, num_fits=3)`. Базовый уровень — доля верных ответов студента по навыку до текущей попытки (на первой — 0.5), считается на тех же тестовых строках. Метрики — по предсказанию правильности каждого ответа.

## ASSISTments 2009–2010, 15 самых частых навыков

| Навык | Строк | BKT AUC | Базовый AUC | BKT RMSE | Базовый RMSE |
|---|---:|---:|---:|---:|---:|
| Equation Solving Two or Fewer Steps | 24253 | 0.656 | 0.666 | 0.446 | 0.460 |
| Percent Of | 22931 | 0.839 | 0.761 | 0.387 | 0.428 |
| Addition and Subtraction Integers | 22895 | 0.799 | 0.780 | 0.406 | 0.424 |
| Conversion of Fraction Decimals Percents | 20992 | 0.694 | 0.681 | 0.455 | 0.477 |
| Volume Rectangular Prism | 19489 | 0.901 | 0.919 | 0.242 | 0.277 |
| Venn Diagram | 18275 | 0.908 | 0.784 | 0.329 | 0.386 |
| Volume Cylinder | 13734 | 0.894 | 0.912 | 0.294 | 0.395 |
| Multiplication and Division Integers | 13159 | 0.765 | 0.704 | 0.387 | 0.443 |
| Area Rectangle | 12934 | 0.875 | 0.957 | 0.172 | 0.258 |
| Addition and Subtraction Fractions | 11334 | 0.733 | 0.726 | 0.422 | 0.462 |
| Area Triangle | 10839 | 0.895 | 0.940 | 0.179 | 0.275 |
| Area Trapezoid | 9288 | 0.871 | 0.906 | 0.308 | 0.366 |
| Proportion | 9054 | 0.692 | 0.697 | 0.454 | 0.475 |
| Ordering Fractions | 8539 | 0.718 | 0.712 | 0.384 | 0.424 |
| Equation Solving More Than Two Steps | 8115 | 0.523 | 0.535 | 0.426 | 0.465 |
| **Среднее** | 225831 | **0.784** | **0.779** | **0.353** | **0.401** |

## Cognitive Tutor, все навыки

| Навык | Строк | BKT AUC | Базовый AUC | BKT RMSE | Базовый RMSE |
|---|---:|---:|---:|---:|---:|
| Calculate unit rate | 5273 | 0.594 | 0.499 | 0.483 | 0.553 |
| Calculate part in proportion with fractions | 3358 | 0.671 | 0.630 | 0.427 | 0.480 |
| Calculate total in proportion with fractions | 2968 | 0.705 | 0.667 | 0.424 | 0.492 |
| Plot terminating proper fraction | 1116 | 0.560 | 0.569 | 0.497 | 0.566 |
| Plot imperfect radical | 923 | 0.622 | 0.607 | 0.437 | 0.492 |
| Plot non-terminating improper fraction | 726 | 0.645 | 0.624 | 0.481 | 0.547 |
| Plot whole number | 590 | 0.419 | 0.543 | 0.293 | 0.453 |
| Plot decimal - thousandths | 564 | 0.610 | 0.448 | 0.475 | 0.578 |
| Plot pi | 417 | 0.444 | 0.575 | 0.477 | 0.556 |
| Finding the intersection, Mixed | 326 | 0.522 | 0.578 | 0.503 | 0.569 |
| Finding the intersection, GLF | 317 | 0.574 | 0.602 | 0.490 | 0.547 |
| Finding the intersection, SIF | 279 | 0.529 | 0.531 | 0.498 | 0.584 |
| **Среднее** | 16857 | **0.575** | **0.573** | **0.457** | **0.535** |

## Параметры (ASSISTments, обучение на всех строках навыка)

| Навык | prior | learn | guess | slip |
|---|---:|---:|---:|---:|
| Equation Solving Two or Fewer Steps | 0.620 | 0.028 | 0.345 | 0.228 |
| Percent Of | 0.058 | 0.013 | 0.535 | 0.001 |
| Addition and Subtraction Integers | 0.540 | 0.006 | 0.437 | 0.079 |
| Conversion of Fraction Decimals Percents | 0.602 | 0.013 | 0.409 | 0.185 |
| Volume Rectangular Prism | 0.699 | 0.004 | 0.546 | 0.005 |
| Venn Diagram | 0.105 | 0.015 | 0.583 | 0.000 |
| Volume Cylinder | 0.669 | 0.012 | 0.009 | 0.124 |
| Multiplication and Division Integers | 0.763 | 0.002 | 0.509 | 0.064 |
| Area Rectangle | 0.892 | 0.013 | 0.024 | 0.023 |
| Addition and Subtraction Fractions | 0.766 | 0.085 | 0.103 | 0.201 |
| Area Triangle | 0.834 | 0.014 | 0.117 | 0.021 |
| Area Trapezoid | 0.796 | 0.009 | 0.011 | 0.131 |
| Proportion | 0.503 | 0.041 | 0.378 | 0.169 |
| Ordering Fractions | 0.630 | 0.063 | 0.515 | 0.068 |
| Equation Solving More Than Two Steps | 0.307 | 0.885 | 0.439 | 0.228 |
| **Медиана** | **0.630** | **0.013** | **0.409** | **0.079** |

Медианы записаны в `params.json` — начальные параметры тем курса.
