import sys
from pathlib import Path

import pytest

from football_pipeline.core.config import DEFAULT_CONFIG_PATH, read_config

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))

from migrate_raw_layout import NEW_PREFIX, compare, migrate, new_key


class FakeS3:
    """Holds objects as {key: (size, etag)} and cannot delete them."""

    def __init__(self, objects):
        self.objects = dict(objects)
        self.copied = []

    def get_paginator(self, name):
        return self

    def paginate(self, Bucket, Prefix):
        return [
            {
                "Contents": [
                    {"Key": key, "Size": size, "ETag": etag}
                    for key, (size, etag) in self.objects.items()
                    if key.startswith(Prefix)
                ]
            }
        ]

    def copy_object(self, Bucket, Key, CopySource):
        self.copied.append(Key)
        self.objects[Key] = self.objects[CopySource["Key"]]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (
            "raw/facts/match_details/fixture_id=1/data.json",
            "raw/api_football/match_details/fixture_id=1/data.json",
        ),
        (
            "raw/dimensions/leagues/league_id=88/data.json",
            "raw/api_football/leagues/league_id=88/data.json",
        ),
    ],
)
def test_only_the_layout_segment_changes(old, new):
    assert new_key(old) == new


def test_a_key_of_another_layout_is_rejected():
    with pytest.raises(ValueError):
        new_key("raw/api_football/fixtures/data.json")


def test_two_objects_may_not_share_a_new_key():
    old = {"raw/facts/a/data.json": (1, "x"), "raw/dimensions/a/data.json": (1, "x")}

    with pytest.raises(ValueError):
        compare(old, {})


OBJECTS = {
    "raw/facts/a/data.json": (1, "a"),
    "raw/facts/b/data.json": (2, "b"),
    NEW_PREFIX + "b/data.json": (2, "stale"),
}


def test_the_plan_changes_nothing():
    client = FakeS3(OBJECTS)

    assert not migrate(client, "bucket", copy=False)
    assert client.objects == OBJECTS


def test_missing_and_differing_objects_are_copied_once():
    client = FakeS3(OBJECTS)

    assert migrate(client, "bucket", copy=True)
    assert migrate(client, "bucket", copy=True)
    assert sorted(client.copied) == [
        NEW_PREFIX + "a/data.json",
        NEW_PREFIX + "b/data.json",
    ]


def test_every_configured_endpoint_writes_to_the_new_layout():
    endpoints = read_config(DEFAULT_CONFIG_PATH)["api"]["endpoints"]

    assert all(
        endpoint["s3_template"].startswith(NEW_PREFIX)
        for endpoint in endpoints.values()
    )
