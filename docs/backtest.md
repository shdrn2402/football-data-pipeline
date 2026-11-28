# Backtest of the Efficiency Index

Run on 2026-11-28 against the [criteria](scouting_mart_spec.md#backtest-criteria) fixed beforehand. The question: does the market value of a player with a high efficiency index grow more often than that of a similar player with a lower one?

## Verdict

**The criteria are not met.** In the three main leagues, 2021 to 2024, the share of players whose value grew was 6.6 points higher in the top group than among comparable players (95% interval 2.1 to 11.3). The threshold, fixed before the result, was 10 points.

| Condition | Result |
|---|---|
| Difference of at least 10 points | no: 6.6 |
| 95% interval above zero | yes |
| Positive in at least 3 of 4 seasons | yes: 2021 to 2023; 2024 was -0.2 |
| Index better than rating and than minutes played | no: both gaps have intervals that include zero |

**What this supports**

- There is a signal: a high index goes with a somewhat higher chance of a rise in value, smaller than the effect asked for.
- The index was not shown to add anything over the average API rating, which is one of its parts. The difference by rating was 5.4 points, and the gap of 1.2 points has an interval from -3.2 to 5.8.
- The difference by season fell from 12.3 points in 2021 to -0.2 in 2024. Four seasons do not show whether that is a trend, and the cause was not examined.

**Other scopes**, reported without a verdict: 10.7 points in the three leagues in 2015 to 2018, where some index metrics were not recorded; 9.7 and 16.8 points in the EFL Championship, where in both periods rating and minutes played did as well as the index or better. None of them changes the verdict.

## Limits

- Players without a next value were left out, and there are more of them outside the top group: 11.0% against 3.3% in the main scope. How this moves the difference was not tested.
- 757 of 3823 players of the main scope had no counterpart in their stratum and were dropped.
- A rise in value is an estimate by Transfermarkt, not proof of talent.
- The weights of the index are an expert choice. This result does not show which of them are right.
- The criteria and the weights were not changed after the result.

The main difference was recomputed independently in SQL (6.63 points, 3066 players).

## Full report

Output of `uv run football-warehouse backtest` on the mart with the dataset snapshot of 2026-11-28. Differences are in percentage points; the bootstrap has a fixed seed.

### Main: three leagues, 2021 to 2024

| | Top group | Rest |
|---|---|---|
| Player seasons with an index | 888 | 3445 |
| Without a start value | 15 of 888 (1.7%) | 98 of 3445 (2.8%) |
| Without a next value, of those with a start value | 29 of 873 (3.3%) | 368 of 3347 (11.0%) |
| Without an age, of those with both values | 0 of 844 (0.0%) | 0 of 2979 (0.0%) |

| Top group by | Difference, points | 95% interval | Compared | Dropped with their stratum |
|---|---|---|---|---|
| index | +6.6 | +2.1 to +11.3 | 3066 | 757 |
| rating | +5.4 | +0.8 to +10.1 | 2979 | 844 |
| minutes | +2.7 | -1.6 to +7.1 | 3095 | 728 |

| Season | Index | Rating | Minutes | Grown: top, rest (index) | Rank correlation |
|---|---|---|---|---|---|
| 2021 | +12.3 | +5.8 | +10.5 | 46.6%, 34.0% | 0.119 |
| 2022 | +7.5 | +9.4 | +0.6 | 43.8%, 35.3% | 0.123 |
| 2023 | +6.6 | +5.9 | -1.1 | 41.3%, 35.6% | 0.029 |
| 2024 | -0.2 | +0.6 | +0.3 | 36.0%, 29.8% | 0.079 |

Median relative growth: top group +0.0%, rest -8.3%. Rank correlation of the index percentile with relative growth: 0.091.

| Gap | Points | 95% interval |
|---|---|---|
| index minus rating | +1.2 | -3.2 to +5.8 |
| index minus minutes | +3.9 | -2.2 to +10.3 |

- difference of at least 10 points: no
- interval above zero: yes
- positive in at least 3 seasons: yes
- **Success: no**
- **The index adds something over both alternatives: no**

### Additional: three leagues, 2015 to 2018

| | Top group | Rest |
|---|---|---|
| Player seasons with an index | 567 | 2198 |
| Without a start value | 11 of 567 (1.9%) | 64 of 2198 (2.9%) |
| Without a next value, of those with a start value | 9 of 556 (1.6%) | 76 of 2134 (3.6%) |
| Without an age, of those with both values | 0 of 547 (0.0%) | 0 of 2058 (0.0%) |

| Top group by | Difference, points | 95% interval | Compared | Dropped with their stratum |
|---|---|---|---|---|
| index | +10.7 | +4.8 to +16.6 | 2063 | 542 |
| rating | +8.1 | +2.3 to +14.3 | 1940 | 665 |
| minutes | +2.4 | -2.4 to +8.0 | 2070 | 535 |

| Season | Index | Rating | Minutes | Grown: top, rest (index) | Rank correlation |
|---|---|---|---|---|---|
| 2015 | +15.3 | +11.6 | +5.1 | 51.2%, 33.0% | 0.236 |
| 2016 | +18.1 | +14.0 | -0.4 | 51.5%, 31.5% | 0.181 |
| 2017 | +6.8 | +6.8 | +3.0 | 47.9%, 27.5% | 0.200 |
| 2018 | +3.1 | +0.2 | +2.2 | 21.6%, 17.1% | 0.036 |

Median relative growth: top group +0.0%, rest -16.7%. Rank correlation of the index percentile with relative growth: 0.168.

| Gap | Points | 95% interval |
|---|---|---|
| index minus rating | +2.6 | -3.6 to +8.6 |
| index minus minutes | +8.3 | +0.4 to +15.7 |

### EFL Championship, 2021 to 2024

| | Top group | Rest |
|---|---|---|
| Player seasons with an index | 430 | 1691 |
| Without a start value | 127 of 430 (29.5%) | 689 of 1691 (40.7%) |
| Without a next value, of those with a start value | 30 of 303 (9.9%) | 167 of 1002 (16.7%) |
| Without an age, of those with both values | 0 of 273 (0.0%) | 0 of 835 (0.0%) |

| Top group by | Difference, points | 95% interval | Compared | Dropped with their stratum |
|---|---|---|---|---|
| index | +9.7 | +1.7 to +18.7 | 952 | 156 |
| rating | +17.6 | +8.8 to +24.4 | 930 | 178 |
| minutes | +14.2 | +5.6 to +22.6 | 887 | 221 |

| Season | Index | Rating | Minutes | Grown: top, rest (index) | Rank correlation |
|---|---|---|---|---|---|
| 2021 | +10.7 | +10.5 | +22.0 | 44.6%, 30.2% | 0.131 |
| 2022 | +15.6 | +11.1 | +8.7 | 43.2%, 26.9% | 0.116 |
| 2023 | -8.6 | +18.9 | +8.5 | 39.0%, 33.3% | 0.111 |
| 2024 | +20.6 | +32.6 | +15.3 | 53.8%, 33.7% | 0.070 |

Median relative growth: top group +0.0%, rest -11.1%. Rank correlation of the index percentile with relative growth: 0.109.

| Gap | Points | 95% interval |
|---|---|---|
| index minus rating | -7.8 | -16.0 to +2.7 |
| index minus minutes | -4.5 | -15.7 to +7.7 |

### EFL Championship, 2015 to 2018

| | Top group | Rest |
|---|---|---|
| Player seasons with an index | 413 | 1616 |
| Without a start value | 72 of 413 (17.4%) | 439 of 1616 (27.2%) |
| Without a next value, of those with a start value | 9 of 341 (2.6%) | 75 of 1177 (6.4%) |
| Without an age, of those with both values | 0 of 332 (0.0%) | 0 of 1102 (0.0%) |

| Top group by | Difference, points | 95% interval | Compared | Dropped with their stratum |
|---|---|---|---|---|
| index | +16.8 | +10.6 to +23.6 | 1316 | 118 |
| rating | +16.9 | +10.3 to +24.1 | 1280 | 154 |
| minutes | +24.7 | +18.7 to +31.9 | 1262 | 172 |

| Season | Index | Rating | Minutes | Grown: top, rest (index) | Rank correlation |
|---|---|---|---|---|---|
| 2015 | +20.8 | +11.6 | +26.9 | 51.2%, 28.1% | 0.261 |
| 2016 | +12.6 | +15.7 | +30.2 | 52.3%, 33.6% | 0.134 |
| 2017 | +19.6 | +19.6 | +27.7 | 53.8%, 33.5% | 0.241 |
| 2018 | +14.0 | +21.4 | +15.2 | 37.5%, 22.5% | 0.190 |

Median relative growth: top group +0.0%, rest +0.0%. Rank correlation of the index percentile with relative growth: 0.209.

| Gap | Points | 95% interval |
|---|---|---|
| index minus rating | -0.1 | -7.5 to +7.4 |
| index minus minutes | -7.9 | -17.0 to +0.5 |
