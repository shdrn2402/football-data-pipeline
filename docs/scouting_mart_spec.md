# Football Scouting Mart Specification

## 1. Goal

Automated first-pass screening of footballers in European stepping-stone leagues: EFL Championship, Eredivisie, Liga Portugal and Belgian Pro League.

The mart serves two tasks:

| Task | Data | Result |
|---|---|---|
| Find talented players by on-pitch efficiency and discipline | API-Football | The efficiency index |
| Check whether high efficiency leads to market value growth, to find undervalued players | API-Football and market values from transfermarkt-datasets | [Backtest](backtest.md) and [market value model](value_model.md) |

Player statistics are the core. Match results are secondary context. Screening and backtesting use finished seasons. The ongoing season is loaded during the paid plan month to demonstrate work with live data.

## 2. Layers

| Layer | Grain | Content |
|---|---|---|
| Staging | player and match | All match statistics with club and league (`stg_player_matches`, with split IDs resolved in `stg_player_matches_resolved`). Profiles, absence periods and injuries are separate staging tables. Team statistics, with expected goals, are in `stg_team_matches` (one row per team and match) |
| `dm_scouting_efficiency` | `(player_id, season)` | One row per player and season for screening |

Staging and the mart are dbt models on ClickHouse; loading raw data from S3 is done in Python.

There is only one mart table. Any split by club or league is built from staging.

A season is identified by its start year. The mart is rebuilt per season across all tracked leagues.

## 3. Mart fields

`Nullable` means "no data". It must never be read as zero.

### Identity and profile

| Field | Type | Description |
|---|---|---|
| `player_id` | `UInt64` | API-Football player ID (key) |
| `season` | `UInt16` | Season start year (key) |
| `player_name` | `String` | Normalized player name |
| `age_at_season_start` | `Nullable(UInt8)` | Age on the first day of the season of the primary league |
| `nationality` | `LowCardinality(Nullable(String))` | Nationality |
| `primary_position` | `LowCardinality(String)` | Position with the most minutes in the season |
| `primary_league_id` | `UInt32` | Tracked league with the most minutes |
| `current_club_id` | `UInt64` | Club of the player's last match in the season |
| `clubs_count` | `UInt8` | Clubs the player appeared for in the tracked leagues |
| `is_season_complete` | `UInt8` | `0` for an ongoing season, whose percentiles are not comparable with finished ones |
| `league_updated_on` | `Date` | Day the fixtures of the primary league were last downloaded for the season. A league that lags behind the others failed to load |
| `league_last_match_on` | `Date` | Last match of the primary league in the season with player statistics loaded |
| `index_metrics_complete` | `UInt8` | `1` if every metric of the index was recorded in the season of the primary league |

### Playing time

| Field | Type | Description |
|---|---|---|
| `matches_played` | `UInt16` | Matches with at least one minute |
| `matches_started` | `UInt16` | Matches in the starting eleven |
| `total_minutes_played` | `UInt32` | Minutes on the pitch |
| `is_eligible` | `UInt8` | `1` if minutes reach the threshold |
| `is_impact_sub` | `UInt8` | `1` if below the threshold with at least 3 goal involvements |

### Attack

| Field | Type |
|---|---|
| `goals`, `assists` | `UInt16` |
| `goals_per_90`, `assists_per_90`, `goal_involvement_per_90` | `Decimal(18,2)` |
| `shots_on_per_90`, `key_passes_per_90`, `dribbles_success_per_90` | `Nullable(Decimal(7,2))` |

### Defence and efficiency

| Field | Type | Description |
|---|---|---|
| `tackles_per_90`, `interceptions_per_90`, `blocks_per_90`, `duels_won_per_90` | `Nullable(Decimal(7,2))` | |
| `duels_won_pct`, `dribbles_success_pct`, `pass_accuracy_pct` | `Nullable(Decimal(7,2))` | `0` to `100`, NULL without a duel, an attempt or a pass |
| `avg_rating` | `Nullable(Decimal(7,2))` | API rating weighted by minutes |
| `saves_per_90`, `goals_conceded_per_90` | `Nullable(Decimal(7,2))` | Goalkeepers only |

### Discipline

| Field | Type | Description |
|---|---|---|
| `yellow_cards`, `red_cards` | `UInt16` | |
| `cards_per_90` | `Decimal(18,2)` | Yellow and red cards |
| `fouls_committed_per_90`, `fouls_drawn_per_90` | `Nullable(Decimal(7,2))` | |
| `penalties_conceded` | `Nullable(UInt8)` | API field `penalty.commited` (spelled this way) |

### Squad presence and suspensions

Informational: these fields enter neither the index nor the percentiles. Injury availability was dropped, see [the assessment](availability_assessment.md).

| Field | Type | Description |
|---|---|---|
| `squad_matches` | `Nullable(UInt16)` | Club matches with lineups, from the first to the last match of the season that lists the player in the lineups or the player statistics, summed over clubs |
| `matches_out_of_squad` | `Nullable(UInt16)` | Those matches that list the player in neither, as the statistics of 2015 to 2019 lack most substitutes. Not a measure of injuries: only 12% to 33% are confirmed as injuries. `NULL`, like `squad_matches`, for a player listed in a single match |
| `suspension_matches_missed` | `Nullable(UInt16)` | `/injuries` rows of type `Missing Fixture` with reason `Red Card`, `Yellow Cards`, `Suspended` or `Red card Suspended`. `NULL` unless `/injuries` has rows for at least 90% of the played matches of every tracked league the player appeared in |

### Context and score

| Field | Type | Description |
|---|---|---|
| `team_points_per_match` | `Nullable(Decimal(7,2))` | Results of the player's clubs, weighted by the player's minutes |
| `position_percentile` | `Nullable(Decimal(5,2))` | Rank among players of the same league, season and position |
| `age_group_percentile` | `Nullable(Decimal(5,2))` | Same, limited to the player's age group |
| `efficiency_index` | `Nullable(Decimal(8,3))` | Composite score |

### Market value

| Field | Type | Description |
|---|---|---|
| `market_value_eur` | `Nullable(Decimal(12,2))` | Latest value on or before 30 June after the season (`ASOF JOIN`), at most 365 days old (`max_valuation_age_days`) |
| `next_season_market_value_eur` | `Nullable(Decimal(12,2))` | The same a year later, if newer than the first cut-off date |
| `value_delta_eur` | `Nullable(Decimal(12,2))` | `next_season_market_value_eur - market_value_eur` |
| `price_growth_pct` | `Nullable(Decimal(10,2))` | Relative growth in percent |

Values are `NULL` for a player without a match in `stg_transfermarkt_matches`, and for a cut-off date later than the loaded dataset snapshot.

## 4. Rules

- **Minutes threshold:** 450, set in configuration. Players below it stay in the mart but get no percentiles and no index.
- **Age groups** (by `age_at_season_start`): under 21, 21 to 23, 24 and older.
- **Impact substitutes:** `is_impact_sub` marks players below the threshold with at least 3 goals and assists combined.
- **No injury availability:** no source records injuries completely and equally for all leagues. Missing records are never read as `healthy`.
- **Suspensions are never estimated:** `/sidelined` misses most of them and card rules differ between leagues, so a league season without `/injuries` keeps `NULL`. Cards from match statistics still cover discipline in every league.
- **Starting eleven:** taken from `lineups.startXI`. The `substitute` flag of the player statistics is not used.
- **Shared player ID:** if a match lists one ID twice, the entry with the most minutes is kept.
- **Split player ID:** a match may name one footballer by one ID in the lineups and another in the statistics. The two are linked inside that match when one lineup entry and one statistics entry share a shirt number that is unique among the unmatched ones, the surnames agree, the two IDs are listed side by side in no match, and either only one has a profile (its ID is used) or both profiles share a birth date (the ID with more matches is used). The ID first chosen for a pair is kept in `player_id_pins`, so later data does not change it. Reviewed pairs in the seed `player_id_overrides` skip the surname and profile conditions. IDs are never merged as a whole. The mart reads `stg_player_matches_resolved`, which keeps `source_player_id`.
- **Missing statistics:** for a player with minutes in a match with statistics, a `null` counting statistic means `0`. For unused substitutes, and for matches where no player has a pass count, it stays `NULL`. `rating` is never filled in.
- **Several clubs or leagues:** statistics are summed. Percentiles use the primary league.
- **Efficiency index:** weighted percentiles with weights per position and a discipline penalty, see below. Weights are fixed before any backtest.
- **Recorded metrics:** in some seasons the source sent no values for a metric, which staging reads as zeros. A count metric is recorded in a league season if its rate is above zero and at least half the median rate of all league seasons; pass accuracy if at least half the passing entries have it. A metric not recorded is `NULL` in the mart.
- **No data leakage:** features use only what was known on the season cut-off date. `next_season_market_value_eur`, `value_delta_eur` and `price_growth_pct` are targets and never feed the index.
- **`Questionable` rows** in `/injuries` are not missed matches.

### Efficiency index

**The weights are a subjective expert choice. They were not derived from data or validated before this version**, and they stay fixed for the backtest. #84 predicts market values; its result is in [value_model.md](value_model.md).

Players with at least 450 minutes are compared with the players of the same season, primary league and position. Each metric becomes the share of that group ranked below (0 to 100, 50 for a group of one). A metric group is the mean of its available metrics.

| Group | Metrics | G | D | M | F |
|---|---|---|---|---|---|
| attack | goals and assists per 90 | 0 | 10 | 25 | 45 |
| creation | shots on target, key passes, successful dribbles per 90 | 0 | 10 | 30 | 30 |
| defence | tackles, interceptions, blocks, duels won per 90 | 0 | 50 | 25 | 5 |
| passing | pass accuracy | 10 | 15 | 10 | 5 |
| rating | API rating weighted by minutes | 20 | 15 | 10 | 15 |
| keeping | saves per 90; goals conceded per 90, fewer is better | 70 | 0 | 0 | 0 |

- The index is the weighted mean of the group scores minus up to 10 points by the card rate rank, so it lies between -10 and 100.
- A group nobody in a comparison group has gives up its weight to the others. A player who lacks a group the others have gets no index.
- `position_percentile` and `age_group_percentile` rank the index within the comparison group.
- Weights are in the dbt seed `position_weights`; the thresholds are dbt variables.

**Comparability across seasons is limited.** Checked on 2026-12-04: tackles and blocks are missing in 2015-2017, pass accuracy in 2015-2019, duels in the Eredivisie and Liga Portugal in 2019 and blocks in 2020. All metrics of the index are recorded from 2021.

**Season scope of backtests and models**, decided on 2026-11-28 before any backtest result: raw, staging and the mart keep every season. The main evaluation uses seasons with `index_metrics_complete`, 2021 to 2024 for those with a next season value. 2015 to 2018 are an additional check, reported with this caveat. 2019 and 2020 stay excluded as pandemic seasons.

#### Why the weights are not learned from data

#83 planned to learn the weights from team matches: the statistics of a team's players against its expected goals (xG). It was dropped on 2026-11-29, while the task was being defined. **No model was trained**, so this is a judgement about the design, not a result.

- **Team, not player:** the sources of the pipeline have xG for teams only. What goes with a high team total need not describe a good player.
- **Metrics that cannot be features:** goals, assists, rating, saves and goals conceded are outcomes of the chances that xG measures, or follow from them. The index groups built on them carry from 25% (defenders) to 90% (goalkeepers) of the weight, and none of it could be learned.
- **Linked by definition:** shots on target and key passes are tied to xG, which is computed from shots, so a large weight for them would prove nothing.
- **Defence:** tackles, interceptions and blocks depend on the course of a match, as a team without the ball makes more of them.

Team xG stays staged in `stg_team_matches`; the mart does not use it.

### Ranking with squad presence

A check required by #70, on finished seasons: the ranking by the index against the index multiplied by `1 - matches_out_of_squad / squad_matches`, in each season, league and position with at least 20 players (2026-11-28).

| Position | Groups | Mean rank correlation | Lowest | Mean shared of the top 10 | Fewest |
|---|---|---|---|---|---|
| D | 39 | 0.881 | 0.748 | 6.6 | 5 |
| F | 39 | 0.95 | 0.856 | 7.6 | 4 |
| G | 39 | 0.946 | 0.847 | 8.9 | 7 |
| M | 39 | 0.92 | 0.809 | 6.9 | 4 |

The factor would change two to four of the top ten on average outside goalkeepers. It rests on a field that mostly does not mean injury, so the mart keeps the index without it.

```sql
WITH scored AS
(
    SELECT season, primary_league_id, primary_position, player_id,
        toFloat64(efficiency_index) AS plain,
        toFloat64(efficiency_index) * (1 - ifNull(matches_out_of_squad / squad_matches, 0)) AS weighted
    FROM dm_scouting_efficiency
    WHERE efficiency_index IS NOT NULL AND squad_matches IS NOT NULL AND is_season_complete
),
ranked AS
(
    SELECT *,
        row_number() OVER (PARTITION BY season, primary_league_id, primary_position ORDER BY plain DESC, player_id) AS plain_place,
        row_number() OVER (PARTITION BY season, primary_league_id, primary_position ORDER BY weighted DESC, player_id) AS weighted_place
    FROM scored
),
groups AS
(
    SELECT season, primary_league_id, primary_position,
        rankCorr(plain, weighted) AS correlation,
        countIf(plain_place <= 10 AND weighted_place <= 10) AS shared_top_10
    FROM ranked
    GROUP BY season, primary_league_id, primary_position
    HAVING count() >= 20
)
SELECT primary_position, count() AS comparison_groups,
    round(avg(correlation), 3) AS avg_rank_correlation, round(min(correlation), 3) AS min_rank_correlation,
    round(avg(shared_top_10), 1) AS avg_shared_of_top_10, min(shared_top_10) AS min_shared_of_top_10
FROM groups
GROUP BY primary_position
ORDER BY primary_position;
```

## 5. Loading rules

Seasons 2015 to 2026 are loaded, the Belgian Pro League from 2020. A run downloads matches of the last 3 days again (`refresh_days`).

Player profiles load weekly (`football_dimensions`), matches and injuries daily (`football_facts`), which ends by rebuilding the mart. Absence periods are loaded by hand only (#78). For matches, one algorithm serves finished and ongoing seasons:

1. Get the fixture list of a league season.
2. Select finished matches by the status of each match.
3. Download details only for matches that are not stored yet.
4. Load ClickHouse and rebuild the mart.

An ongoing season also needs:

| Case | Behaviour |
|---|---|
| Postponed, abandoned or cancelled match | Not finished, no details. A later run sees the new date or status |
| Late or corrected match details | Matches of the last days are downloaded again |
| New injuries | Refreshed regularly, not only when missing |
| Daily run | Scheduled |

A daily snapshot of the fixture list stays in S3, so changes can be replayed after the paid plan ends. Tests cover a postponed match that is played later, a moved date and corrected statistics. An as-of date shows incremental loading on a finished season, but it cannot show rescheduling: the API returns the final state.

## 6. Data sources

| Data | Endpoint | Notes |
|---|---|---|
| Match statistics, events, lineups | `/fixtures` with `id` (one match) or `ids` (up to 20 matches) | One request per 20 matches with `ids` |
| Injuries per match | `/injuries` with `league` and `season` | No injury dates. Reasons include cards, suspensions and national team duty. The mart takes suspensions from it |
| Absence periods | `/sidelined` with `players`, at most 20 per request | Includes suspensions. Players without periods are omitted. No mart field uses it since #70 |
| Age and nationality | `/players` with `league` and `season`, 20 players per page | Age is computed from the date of birth, as the `age` field is the current one |
| Market value | [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets): `player_valuations` and `players` | See below |

Observed on 2026-11-27: Eredivisie 2023 `/injuries` returned 1769 rows for 297 players in one request. Match events have no ID of their own, so the details of a match must be replaced as a whole.

### Source quality findings

First checked on 2026-11-27, mostly on small samples. Rows dated 2026-12-04 were recounted on all loaded matches: 15408 matches of 2015 to 2026.

| Finding | Evidence |
|---|---|
| `/injuries` has no data for Liga Portugal and the Belgian Pro League | It has rows from 2020, then only for April and May. From 2021 EFL Championship and Eredivisie have them every season; Liga Portugal and the Belgian Pro League none, except 30 rows in Belgium in 2021, and 77 and 144 rows in 2025. The league coverage flag is off for 2021 to 2024 and 2026, and on for 2025 (2026-12-04) |
| `/sidelined` agrees well with `/injuries` | For 20 often injured Eredivisie players, its periods cover 161 of 171 injury absences. One player had none of 6 covered |
| `/sidelined` misses most suspensions | Of the suspension absences in `/injuries` 2023, its suspension periods cover 20 of 113 (18%) in Eredivisie and 12 of 110 (11%) in EFL Championship. Matches inside those periods are mostly confirmed: 20 of 21 and 12 of 18 |
| `/sidelined` is still updated, unevenly across samples | For the 55 players of Ajax 2023 the newest period starts on 2026-10-28. In earlier samples of about 80 players nothing started after September 2025 |
| Date of birth and nationality are filled for almost all players | 306 of 12431 profiles lack a date of birth and 261 a nationality (2026-12-04) |
| `passes.accuracy` is a number of accurate passes, not a percentage | Never above `passes.total` in 431841 player matches with passes (2026-12-04) |
| A missing counting statistic of a player who played is `null` | In 2020 to 2025 goals, shots on target, key passes and tackles of a player with minutes are always `null`, never `0`. In 2015 to 2019 shots on target and key passes also use `0`, and in 2026 all four do. Cards always use `0`. Staging reads `null` as `0` either way (2026-12-04) |
| `end: null` in `/sidelined` | 14 periods starting in 2024 and 2025, none followed by a newer period in these samples |
| `/players` pages in 2023 | 59, 49, 43 and 37 for Championship, Eredivisie, Liga Portugal and Belgium |
| `/players` covers match details | 92 players with minutes have no profile: 0.12% of the minutes played (2026-12-04) |
| `passes.accuracy` can be missing | In 2020 to 2026, 3371 of 279032 player matches with passes lack it, kept as `NULL`. Before 2020 whole seasons lack it, see recorded metrics (2026-12-04) |
| `/sidelined` types are free text | Most frequent for Ajax 2023: `Knock`, `Knee Injury`, `Unknown`, `Hamstring`, `Illness` |
| `substitute` flag is unreliable | In 6028 of 30000 team matches with lineups it marks every player of the team as a starter: about half of those of 2015 to 2019 (5549 of 11276) and 482 of 1132 in 2026, but one in 2020 to 2025. `lineups.startXI` held 11 in all of them (2026-12-04) |
| One ID for two people | 16 cases in 15408 matches. The profile belongs to the player who played (2026-12-04) |
| Players without an ID | 198 entries in 142 matches, 75 of them with minutes. They are left out of staging (2026-12-04) |
| `/sidelined` coverage on full seasons 2023 | Of the injury absences in `/injuries`, covered: 71.3% in EFL Championship (3338 absences) and 91.4% in Eredivisie (559). Without periods that lack an end date: 67.6% and 82.2%. The earlier 161 of 171 came from often injured players |
| `/sidelined` is not usable for the ongoing season | Coverage of 2026: 18.0% and 27.3%, all of it from periods without an end date; with closed periods 0%. Only 40 periods start in 2026, against 2537 in 2025 |
| Team `expected_goals` starts in 2023 | In the tracked leagues no team match of 2022 has it; 98% to 99.8% of those of 2023 to 2026 do (2026-11-28) |
| Player goals and the score differ by own goals | In 1217 of 29946 finished team matches. Own goals in the events, which name the team credited with the goal, explain 1180; in the other 37 the score is higher than the player goals (2026-12-04) |
| One footballer under two IDs | Lineups and statistics of a match can disagree on the ID. The rule above with the reviewed pairs cut the team matches without 11 starters from 996 to 98 (2026-12-04) and the minutes of players without a profile by about two thirds (2015-2026, 2026-11-28) |
| Suspensions in `/injuries` agree with red cards | In EFL Championship and Eredivisie 2021 to 2025, rows with reason `Red Card` or `Red card Suspended` are 0.96 to 1.51 times the red cards of match statistics in each league season. A ban can last several matches, and cards in cups are not loaded. No other reason names a suspension (2026-12-04) |
| A shared birth date does not prove one person | The rule linked the profiles of Lynnt and Sem Audoor, born the same day. A reviewed pair corrects it |

### Market value source

Checked on 2026-11-27 on files dated 2026-09-05. `player_valuations` holds 656301 rows (player, date, value in EUR, club) from 2000-01-20 to 2026-06-12, with no duplicate player and date. `players` holds date of birth, citizenship and position. `clubs` is not needed.

| Finding | Rule or consequence |
|---|---|
| EFL Championship has no competition code and no clubs in `clubs`. Valuations of its clubs carry other codes or none | Join by player and take the league from API-Football. Measure the coverage of Championship players |
| Fewer players are valued in recent years: 27890 in 2023, 19628 in 2024, 18951 in 2025 | Some players have no next season value, possibly not at random. Report the share in the backtest |
| Valuations cluster in June and December | Cut off at the end of June and limit the age of a valuation |
| `players` holds current and highest values | Never use them as features. Take values only from `player_valuations` |
| Date of birth is filled for 5002 of 5004 players seen in the Dutch, Portuguese and Belgian competition codes since July 2022. Only 2 rows of the file share name and date of birth | Match players by full name and date of birth from API-Football profiles, since match details give short names |
| The dataset repository declares CC0; the data comes from Transfermarkt, whose terms were not checked | See the decision below |

#### Checked again on 2026-11-28

The [repository](https://github.com/dcaribou/transfermarkt-datasets) README links the files and states that updates are paused: data up to 2026-07-06, valuations up to 2026-06-12. Players with at least 450 minutes in a season were matched by date of birth and name (full name, name within the full name, or the only matching surname of that birth date):

| League | Matched, 2015-2025 | A value that season and the next, 2015-2024 |
|---|---|---|
| Eredivisie | 97% to 99% | 82% to 97% |
| Liga Portugal | 96% to 99% | 73% to 98% |
| Belgian Pro League (from 2020) | 97% to 99% | 82% to 98% |
| EFL Championship | 72% to 80% | 39% to 76%, 39% in 2024 |

A value counts if it is at most a year old at the end of June; the next one must be later than the first cut-off. About 7% of the player seasons matched on the weakest rule, whose accuracy is not checked yet.

#### Check of the matches

`stg_transfermarkt_matches` applies the three rules to every profile. They were first checked as measured above (2026-11-28). As a check that does not use names, a player season of a matched player (450 minutes or more, 2015 to 2025) agrees if a valuation of that season, July to June, names a club of the player in API-Football. The club names of a team are those seen in at least 3 player seasons and 5% of its most frequent name among full name matches.

| Rule | Player seasons with valuations | Club agrees | Players never agreeing |
|---|---|---|---|
| full name | 7825 | 99.1% | 21 of 3235 |
| name within full name | 4500 | 98.0% | 29 of 1806 |
| only matching surname | 1074 | 96.6% | 8 of 392 |

Surname matches paired with another surname match's player agree in 1% of cases, so agreement is informative. Of the 8 surname players who never agree, 6 are the same footballer, whose valuations name another club (such as the parent club of a loan), and 2 are wrong: another player born the same day, matched by a shared surname or by the suffix `Júnior`. Several of our players share one Transfermarkt player in 25 cases, mostly split IDs; the surname rule also gave one twin the other's record.

Changed after this check, reviewed on 2026-11-28; the table above predates the change:

- A suffix (`Junior`, `Jr`, `Filho`, `Neto`, `Sobrinho`) is not a shared surname.
- A surname match is dropped if a stronger rule gives the same Transfermarkt player to someone else.
- Reviewed wrong pairs are listed in the seed `transfermarkt_match_rejections`, and reviewed right pairs that the rules miss in `transfermarkt_match_overrides` (rule `reviewed`).

The rule changes and the rejection removed 10 matches and added none. One removed match was right: `Deni Júnior` is Denilson Pereira Junior, whose clubs agree, so it is restored as a reviewed pair, giving 9611 matches. Another removed one is a split ID of a matched player (Jørgen Strand Larsen).

#### Decision

Use the dataset for this non-commercial study project:

- Name the source openly. Download the files once into the private landing bucket; never commit or redistribute them.
- Backtest on Eredivisie, Liga Portugal and the Belgian Pro League. Report the EFL Championship separately: its values are missing often and possibly not at random.
- Seasons 2025 and later have no next season value.
- Check a sample of the weakest matches before using them.

### Backtest criteria

Result: [backtest](backtest.md).

Fixed on 2026-11-28, before any value was compared with the index. The question: does the value of a player with a high efficiency index grow more often than that of a similar player with a lower one? A rise in value is not proof of talent, and a positive result would not show that the weights are right. The result is recorded whatever it is.

**Players and values**

- Player seasons of the mart with an index.
- Leagues: Eredivisie, Liga Portugal and the Belgian Pro League together. The EFL Championship gets the same calculations, reported separately and without a verdict.
- Seasons, by start year: 2021 to 2024 decide the verdict, 2015 to 2018 are an additional check, 2019 and 2020 are excluded.
- Start value: the latest valuation on or before 30 June that ends the season, at most 365 days old.
- Next value: the latest valuation on or before 30 June a year later, at most 365 days old and later than the first of those dates.
- A player grew if the next value is above the start value.
- A player without a next value is left out of the comparison. The share of such players is reported for both groups.

**Comparison**

- Top group: `position_percentile` of 80 or more, which ranks within the league, season and position. The rest of that group is the comparison.
- Players are compared only within a stratum: league, season, position, age group and third of the start value. The thirds split the players with a start value of a league season.
- A stratum without both a top player and another one is left out, and the number of players dropped this way is reported.
- Main measure: the share grown of the top group minus that of the rest in each stratum, averaged over strata with the number of top players as the weight.
- 95% interval: percentile bootstrap that resamples players with all their seasons, 10000 resamples with a fixed seed. Strata and thirds are not recomputed.

**Success**, all three:

1. The pooled difference of 2021 to 2024 is at least 10 percentage points.
2. Its interval lies above zero.
3. The difference is positive in at least 3 of the 4 seasons.

**Does the index add anything?** The same calculation with the top group taken by average API rating, and by minutes played, ranked within the same league, season and position. The index adds something only if its difference exceeds that of each alternative and the interval of the gap, from the same resamples, lies above zero.

**Secondary measures**, with no threshold: the median relative growth of both groups, and the rank correlation of `position_percentile` with relative growth.

### Market value model

#84.

**Question:** do the statistics of a player predict the change of their market value better than price, age, position and league alone? The scope is one linear regression, with no search over other models, and the result is recorded whatever it is.

**Target:** `ln(next_season_market_value_eur / market_value_eur)`. A doubling and a halving have the same size with opposite signs, whatever the price.

**Players:** eligible (450 minutes), with both market values and with every feature and the efficiency index known. Goalkeepers are excluded: the features do not describe their play, and there are too few of them for a model of their own. The main evaluation trains and tests on the Eredivisie, Liga Portugal and the Belgian Pro League: 954 player seasons in 2021, 869 in 2022, 771 in 2023 and 935 in 2024 (counted on 2026-11-30). The Championship is reported separately, as its values are missing often and possibly not at random: its models and baselines are trained on its own earlier seasons and tested on it, with the same time split. A model of the three leagues is not applied to it, as the effect of an unseen league is unknown.

**Features:** logarithm of `market_value_eur`, `age_at_season_start`, `primary_position`, `primary_league_id`, `total_minutes_played`, `goal_involvement_per_90`, `key_passes_per_90`, `tackles_per_90`, `interceptions_per_90`, `avg_rating`, `shots_on_per_90`, `dribbles_success_per_90`, `blocks_per_90`, `duels_won_per_90`, `pass_accuracy_pct`. Position and league enter as indicator variables. Nothing derived from the next value is a feature, and neither is the efficiency index.

**Training set:** the dbt model `dm_value_training` selects these player seasons from the mart and computes the target. It holds no next value, and is rebuilt with the mart.

**Time split:** cross-validation by time with a growing window. A next value is known a year after the features, so only earlier seasons are used for training.

| Train | Test |
|---|---|
| 2021 | 2022 |
| 2021, 2022 | 2023 |
| 2021 to 2023 | 2024 |

It only evaluates: no feature, setting or model is chosen by its result.

**Baselines**, trained and tested on the same players: an unchanged value (a prediction of 0); the value and age baseline, least squares on the logarithm of the current value, age, position and league; the index baseline, the same with `efficiency_index` added. Position and league enter them as in the model.

**Error:** RMSE of the target, the quantity least squares minimizes. Mean absolute error is reported without a verdict.

**Success**, all four:

1. The RMSE pooled over the three tests is at least 3% below that of the value and age baseline. The 3% is a judgement, not derived from data.
2. The 95% interval of this gain lies above zero: a percentile bootstrap that resamples players with all their seasons, 10000 resamples with a fixed seed, without refitting the models.
3. The gain is positive in each of the three tests.
4. The pooled RMSE is below that of the unchanged value and of the index baseline.

**Reported without a verdict:** the results by price group (below 200k, 200k to 500k, 500k to 1.5m, from 1.5m euros) and for the Championship, the share of players without a next value, and whether the top fifth of predicted growth in each league season grew more often than the rest.

**Known limits:** one weight per feature for all positions, only three tests, and players without a next value are left out. The feature set was revised after an earlier evaluation on the same test seasons.

A forecast for the players of season 2025 is optional. It cannot be verified, as their next values are not in the loaded dataset.

## 7. Open questions

- Within a recorded league season, what if only some statistics of a match are covered? Not checked. Staging reads a `null` counting statistic of a player with minutes as `0` only in a match that has statistics (see the rules).
