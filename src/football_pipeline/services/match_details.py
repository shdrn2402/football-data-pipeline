import logging
import time
from datetime import date, timedelta

from football_pipeline.domain.schemas import DataEnvelope, Metadata
from football_pipeline.extractors.football_api import fetch_data
from football_pipeline.storage.s3 import (
    build_s3_key,
    list_s3_keys,
    read_json_from_s3,
    upload_to_s3,
)

logger = logging.getLogger(__name__)

ENDPOINT = "match_details"
# The API limit of the "ids" parameter.
MAX_BATCH_SIZE = 20
DETAIL_SECTIONS = ("events", "lineups", "statistics", "players")


class IncompleteMatchError(ValueError):
    """A match came without a detail section or an ID, so the response format is off."""


def select_finished_fixtures(
    snapshot: dict, finished_statuses: list[str], as_of_date: str | None = None
) -> list[dict]:
    """Returns finished matches of a fixtures snapshot, oldest first.

    Postponed, abandoned and cancelled matches have another status, so they are
    picked up by a later run once they are played.

    Args:
        snapshot (dict): A fixtures snapshot.
        finished_statuses (list[str]): Statuses of a played match.
        as_of_date (str | None): Leaves out matches played after this date.
    """
    finished = [
        item["fixture"]
        for item in snapshot["payload"]["response"]
        if item["fixture"]["status"]["short"] in finished_statuses
        and (as_of_date is None or item["fixture"]["date"][:10] <= as_of_date)
    ]
    return sorted(finished, key=lambda fixture: (fixture["date"], fixture["id"]))


def find_fixtures_to_download(
    config: dict,
    league_id: int,
    season: int,
    snapshot_date: str,
    as_of_date: str | None = None,
    refresh_days: int = 0,
) -> list[int]:
    """Returns matches to download: those not stored yet, then recent stored ones.

    A stored match is recent if it was played within refresh_days before the
    as-of date, or before the snapshot date without one.
    """
    endpoints = config["api"]["endpoints"]
    bucket = config["aws_s3_landing_bucket"]
    template = endpoints[ENDPOINT]["s3_template"]

    snapshot_key = build_s3_key(
        endpoints["fixtures"]["s3_template"],
        league=league_id,
        season=season,
        snapshot_date=snapshot_date,
    )
    finished = select_finished_fixtures(
        read_json_from_s3(bucket, snapshot_key),
        endpoints[ENDPOINT]["finished_statuses"],
        as_of_date,
    )
    stored = list_s3_keys(bucket, prefix=template.partition("{")[0])
    reference = date.fromisoformat(as_of_date or snapshot_date)
    oldest_recent = (reference - timedelta(days=refresh_days)).isoformat()

    new, recent = [], []
    for fixture in finished:
        if build_s3_key(template, fixture=fixture["id"]) not in stored:
            new.append(fixture["id"])
        elif refresh_days and fixture["date"][:10] >= oldest_recent:
            recent.append(fixture["id"])
    logger.info(
        f"Snapshot has {len(finished)} finished matches: {len(new)} not stored yet, "
        f"{len(recent)} stored ones to download again."
    )
    return new + recent


def has_number(record: dict | None, name: str) -> bool:
    """Tells whether a record holds a positive number, as every ID and season is."""
    value = (record or {}).get(name)
    return isinstance(value, int) and value > 0


def find_missing_ids(item: dict) -> list[str]:
    """Returns the IDs of a match that are missing or 0, which the warehouse needs.

    An empty players section names no team, so it lacks none.
    """
    league = item.get("league")
    missing = [
        f"league {name}" for name in ("id", "season") if not has_number(league, name)
    ]
    teams = [(side or {}).get("team") for side in item["players"] or []]
    if not all(has_number(team, "id") for team in teams):
        missing.append("team id in players")
    return missing


def store_match(
    config: dict, item: dict, response: dict, params: dict, snapshot_date: str
) -> None:
    """Writes the details of one match as its own object, replacing any older one.

    Raises:
        IncompleteMatchError: If the response lacks a detail section altogether, or
            the ID of the league, the season or a team. Nothing is written then, so
            a good object stored before stays.
    """
    fixture_id = item["fixture"]["id"]
    absent = [section for section in DETAIL_SECTIONS if section not in item]
    if absent:
        raise IncompleteMatchError(
            f"Fixture {fixture_id} came without sections: {absent}."
        )
    if missing := find_missing_ids(item):
        raise IncompleteMatchError(f"Fixture {fixture_id} came without: {missing}.")
    # Coverage differs between leagues, so an empty section is not an error.
    empty = [section for section in DETAIL_SECTIONS if not item[section]]
    if empty:
        logger.warning(f"Fixture {fixture_id} has empty sections: {empty}.")

    envelope = DataEnvelope(
        _metadata=Metadata(
            endpoint=ENDPOINT, params=params, snapshot_date=snapshot_date
        ),
        payload={**response, "results": 1, "response": [item]},
    )
    upload_to_s3(
        envelope.model_dump(by_alias=True, mode="json"),
        config["aws_s3_landing_bucket"],
        build_s3_key(
            config["api"]["endpoints"][ENDPOINT]["s3_template"], fixture=fixture_id
        ),
    )


def run_match_details_pipeline(
    config: dict,
    snapshot_date: str,
    league_id: int | None = None,
    season: int | None = None,
    fixture_id: int | None = None,
    max_fixtures: int | None = None,
    as_of_date: str | None = None,
    refresh_days: int | None = None,
) -> None:
    """
    Downloads match details to S3, one object per match.

    Takes finished matches of the league season from the fixtures snapshot of
    snapshot_date. Stored matches are skipped, so an interrupted or limited run
    continues where it stopped; only recently played ones are downloaded again.

    One bad match does not stop the others. A match the API omits is logged and
    requested again by the next run, as it is still not stored; the warehouse
    quarantines it and raises the alarm if it stays missing. A match without a
    detail section, a league, a season or a team ID fails the run, but only after
    every batch is processed.

    Args:
        config (dict): Application configuration with secrets.
        snapshot_date (str): Date of the fixtures snapshot to read.
        league_id (int | None): League of the snapshot.
        season (int | None): Season of the snapshot.
        fixture_id (int | None): Downloads this match only, even if it is stored.
        max_fixtures (int | None): Matches per run, overrides the configuration.
        as_of_date (str | None): Acts as if later matches had not been played.
        refresh_days (int | None): Overrides the configuration. Defaults to 0 with
            an as-of date, so such runs download only new matches.

    Raises:
        ValueError: If filters or settings are invalid, a match came without a
            detail section or an ID, or the API omits the match named by fixture_id.
    """
    endpoint_config = config["api"]["endpoints"][ENDPOINT]
    limits = config["api"]["limits"]
    batch_size = endpoint_config["batch_size"]
    if max_fixtures is None:
        max_fixtures = endpoint_config["max_fixtures_per_run"]
    if not 1 <= batch_size <= MAX_BATCH_SIZE:
        raise ValueError(f"batch_size must be from 1 to {MAX_BATCH_SIZE}.")
    if max_fixtures < 1:
        raise ValueError("The number of fixtures per run must be positive.")
    if refresh_days is None:
        refresh_days = 0 if as_of_date else endpoint_config["refresh_days"]
    if refresh_days < 0:
        raise ValueError("refresh_days cannot be negative.")

    if fixture_id is not None:
        selected = [fixture_id]
    elif league_id is None or season is None:
        raise ValueError(f"'{ENDPOINT}' needs a fixture, or a league and a season.")
    else:
        wanted = find_fixtures_to_download(
            config, league_id, season, snapshot_date, as_of_date, refresh_days
        )
        selected = wanted[:max_fixtures]
        if left := len(wanted) - len(selected):
            logger.warning(f"{left} matches are left for the next run.")

    omitted: list[int] = []
    rejected: list[str] = []
    for start in range(0, len(selected), batch_size):
        if start:
            time.sleep(limits["delay_seconds"])
        batch = selected[start : start + batch_size]
        params = (
            {"id": batch[0]}
            if batch_size == 1
            else {"ids": "-".join(str(item) for item in batch)}
        )
        response = fetch_data(
            url=config["api"]["base_url"] + endpoint_config["path"],
            headers={config["api"]["headers"]["key_name"]: config["api_football_key"]},
            timeout=(limits["timeout_connect"], limits["timeout_read"]),
            query_params=params,
            delay_seconds=limits["delay_seconds"],
            max_retries=limits["max_retries"],
            retry_delay_seconds=limits["retry_delay_seconds"],
        )

        returned = {item["fixture"]["id"]: item for item in response["response"]}
        for requested in batch:
            if requested not in returned:
                omitted.append(requested)
                continue
            try:
                store_match(
                    config, returned[requested], response, params, snapshot_date
                )
            except IncompleteMatchError as error:
                logger.error(str(error))
                rejected.append(str(error))

    stored = len(selected) - len(omitted) - len(rejected)
    logger.info(f"Stored details of {stored} of {len(selected)} matches.")
    if omitted:
        message = f"The API returned no data for fixtures: {omitted}."
        # A match asked for by name has no later run to pick it up.
        if fixture_id is not None:
            raise ValueError(message)
        logger.warning(message)
    if rejected:
        raise ValueError(" ".join(rejected))
