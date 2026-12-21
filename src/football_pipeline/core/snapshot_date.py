from datetime import UTC, datetime
from typing import Any

import click


def utc_today() -> str:
    """Returns the current UTC date as "YYYY-MM-DD"."""
    return datetime.now(UTC).date().isoformat()


class SnapshotDate(click.DateTime):
    """Command line type of a snapshot date, passed on as "YYYY-MM-DD" text.

    S3 keys are compared as text, so "2026-12-1" must become "2026-12-01". A future
    date is rejected: its snapshot would stay the latest one until that day.
    """

    name = "snapshot date"

    def __init__(self) -> None:
        super().__init__(["%Y-%m-%d"])

    def convert(
        self, value: Any, param: click.Parameter | None, ctx: click.Context | None
    ) -> str:
        snapshot_date = super().convert(value, param, ctx).date().isoformat()
        today = utc_today()
        if snapshot_date > today:
            self.fail(
                f"{snapshot_date} is in the future, today is {today} (UTC).", param, ctx
            )
        return snapshot_date
