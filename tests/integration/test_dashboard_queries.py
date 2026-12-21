"""The dashboard queries run against the mart, with and without their filters."""

import re
from pathlib import Path

from test_mart import build, insert_market_player, insert_match, insert_profile, player

from football_pipeline.warehouse import clickhouse

QUERIES = Path(__file__).resolve().parents[2] / "dashboards" / "scouting"


def run(name, **variables):
    """Runs a query as Metabase would: an optional clause needs its variable."""
    sql = (QUERIES / f"{name}.sql").read_text()

    def optional(match):
        clause = match.group(1)
        names = re.findall(r"{{(\w+)}}", clause)
        return clause if all(n in variables for n in names) else ""

    sql = re.sub(r"\[\[(.*?)\]\]", optional, sql, flags=re.DOTALL)
    for key, value in variables.items():
        literal = f"'{value}'" if isinstance(value, str) else str(value)
        sql = sql.replace(f"{{{{{key}}}}}", literal)
    return [row.split("\t") for row in clickhouse.execute(sql).splitlines()]


def scouting_data():
    """Two valued forwards, 21 and 20 at the season start of 2023-09-01.

    The older one scores and ranks on top.
    """
    for player_id in (1, 2):
        born = f"2002-09-{player_id:02d}"
        insert_profile(player_id, born, name="John Smith")
        insert_market_player(player_id, born, {"2024-06-01": 500_000})
    insert_match(1, [player(1, minutes=450, goals=3), player(2, minutes=450)])
    build()


def test_top_players_are_ranked_and_filtered(database):
    scouting_data()

    rows = run("top_players", season=2023)
    assert [row[1:3] + [row[6]] for row in rows] == [
        ["Eredivisie", "Forward", "100"],
        ["Eredivisie", "Forward", "0"],
    ]
    filters = {"league": "Eredivisie", "position": "Forward", "max_age": 21}
    assert len(run("top_players", season=2023, **filters)) == 2
    assert [row[3] for row in run("top_players", season=2023, max_age=20)] == ["20"]
    assert run("top_players", season=2023, league="Liga Portugal") == []
    assert run("top_players", season=2023, position="Defender") == []


def test_young_prospects_are_the_cheap_top_fifth(database):
    scouting_data()

    rows = run("young_prospects", season=2023, position="Forward")

    assert [(row[3], row[6], row[7]) for row in rows] == [("21", "100", "500000")]


def test_coverage_counts_players_and_values(database):
    scouting_data()

    assert run("coverage") == [
        ["2023", "Eredivisie", "2", "2", "2026-11-01", "2023-09-01"]
    ]
