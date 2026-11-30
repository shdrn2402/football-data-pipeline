# Market Value Model

Run on 2026-11-30 with the code of commit `7a696b5`, against the [rules](scouting_mart_spec.md#market-value-model). The question: do the statistics of a player predict the change of their market value better than price, age, position and league alone?

## Verdict

**The criteria are not met.** In the three main leagues the error (RMSE) of the model was 1.24% below that of the value and age baseline (95% interval 0.28% to 2.17%) over 2575 player seasons of 2022 to 2024. The threshold was 3%.

| Condition | Result |
|---|---|
| Gain of at least 3% over value and age | no: 1.24% |
| 95% interval of the gain above zero | yes |
| Gain in each test season | yes: 1.68%, 1.09%, 0.95% |
| Error below the unchanged value and the index baseline | yes: 0.5431 against 0.5952 and 0.5446 |

**What this supports**

- There is a signal: the playing statistics lowered the error a little in each test season, much less than the threshold asked for.
- The model had only a slightly lower error than the baseline with the efficiency index (0.5431 against 0.5446). The difference between the two was not tested.
- All three regressions had a lower error than predicting an unchanged value (0.595). No interval was computed for that difference.
- Players in the top fifth of predicted growth grew more often than the rest: 57.7% against 31.5%. The prediction also uses price, age, position and league, and the same share was not computed for a baseline, so this says nothing about what the statistics add.

**EFL Championship**, reported without a verdict: a gain of 2.75% (interval -0.37% to 5.71%) over 658 player seasons, negative in 2023 (-1.28%). It does not change the verdict.

## Limits

- The feature set was revised after an earlier evaluation on the same test seasons, so the gain and its interval may be optimistic.
- Players without a next value were left out: up to 20.9% of a season in the main leagues (2023) and 31.9% in the Championship (2022). How this moves the result was not tested.
- One weight per feature for all positions, only linear effects, and only three test seasons.
- The bootstrap does not refit the models, so the uncertainty of the weights is not in the interval.
- A market value is an estimate by Transfermarkt, not a transfer fee or proof of talent.

The regressions were not recomputed outside the pipeline.

## Full report

Output of `uv run football-warehouse value-model` on the mart with the market value dataset snapshot of 2026-11-28. A gain is the share by which the RMSE of the model is below that of the value and age baseline. The players without a next value are counted among those who meet every other rule.

### Main: three leagues

| Season | Rows | Without a next value |
|---|---|---|
| 2021 | 954 | 45 of 999 (4.5%) |
| 2022 | 869 | 121 of 990 (12.2%) |
| 2023 | 771 | 204 of 975 (20.9%) |
| 2024 | 935 | 5 of 940 (0.5%) |

Errors over the 2575 rows of the test seasons:

| Prediction | RMSE | Mean absolute error |
|---|---|---|
| unchanged | 0.5952 | 0.4327 |
| model | 0.5431 | 0.4109 |
| value_age | 0.5499 | 0.4140 |
| index | 0.5446 | 0.4107 |

Gain of the model over value and age: +1.24%, 95% interval +0.28% to +2.17%.

| Test season | Gain |
|---|---|
| 2022 | +1.68% |
| 2023 | +1.09% |
| 2024 | +0.95% |

| Price group | Rows | RMSE model | RMSE value and age | Gain |
|---|---|---|---|---|
| below 200k | 33 | 0.4222 | 0.4712 | +10.39% |
| 200k to 500k | 276 | 0.4373 | 0.4315 | -1.33% |
| 500k to 1.5m | 871 | 0.6168 | 0.6300 | +2.10% |
| from 1.5m | 1395 | 0.5147 | 0.5181 | +0.65% |

Grew: top fifth of predicted growth 300 of 520 (57.7%), the rest 648 of 2055 (31.5%).

- gain of at least 3% over value and age: no
- interval of the gain above zero: yes
- gain in each test season: yes
- below the unchanged value and the index baseline: yes
- **Success: no**

### EFL Championship, without a verdict

| Season | Rows | Without a next value |
|---|---|---|
| 2021 | 350 | 5 of 355 (1.4%) |
| 2022 | 254 | 119 of 373 (31.9%) |
| 2023 | 213 | 59 of 272 (21.7%) |
| 2024 | 191 | 1 of 192 (0.5%) |

Errors over the 658 rows of the test seasons:

| Prediction | RMSE | Mean absolute error |
|---|---|---|
| unchanged | 0.5731 | 0.3941 |
| model | 0.5095 | 0.3726 |
| value_age | 0.5239 | 0.3824 |
| index | 0.5150 | 0.3774 |

Gain of the model over value and age: +2.75%, 95% interval -0.37% to +5.71%.

| Test season | Gain |
|---|---|
| 2022 | +5.44% |
| 2023 | -1.28% |
| 2024 | +3.22% |

| Price group | Rows | RMSE model | RMSE value and age | Gain |
|---|---|---|---|---|
| below 200k | 0 | | | |
| 200k to 500k | 24 | 0.7097 | 0.7239 | +1.96% |
| 500k to 1.5m | 141 | 0.5320 | 0.5565 | +4.40% |
| from 1.5m | 493 | 0.4909 | 0.5023 | +2.25% |

Grew: top fifth of predicted growth 94 of 133 (70.7%), the rest 148 of 525 (28.2%).
