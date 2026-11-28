"""Copies raw objects to the layout raw/<source>/<endpoint>/... (issue #75).

Without --copy it only reports what is left to do. It never deletes: the old
objects are removed separately, after the checks pass.

    uv run python scripts/migrate_raw_layout.py          # plan and check
    uv run python scripts/migrate_raw_layout.py --copy   # copy, then check
"""

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import boto3

from football_pipeline.core.config import load_env

OLD_PREFIXES = ("raw/facts/", "raw/dimensions/")
NEW_PREFIX = "raw/api_football/"
WORKERS = 16


def new_key(old_key: str) -> str:
    """Returns the key of an object in the new layout.

    Raises:
        ValueError: If the key is not under an old prefix.
    """
    for prefix in OLD_PREFIXES:
        if old_key.startswith(prefix):
            return NEW_PREFIX + old_key.removeprefix(prefix)
    raise ValueError(f"Not a key of the old layout: {old_key}")


def list_objects(client, bucket: str, prefix: str) -> dict[str, tuple[int, str]]:
    """Returns the size and ETag of every object under a prefix."""
    pages = client.get_paginator("list_objects_v2").paginate(
        Bucket=bucket, Prefix=prefix
    )
    return {
        item["Key"]: (item["Size"], item["ETag"])
        for page in pages
        for item in page.get("Contents", [])
    }


def compare(old: dict, new: dict) -> tuple[list[str], list[str]]:
    """Returns old keys without a copy, and old keys whose copy differs.

    Raises:
        ValueError: If two old keys would share one new key.
    """
    targets = {key: new_key(key) for key in old}
    if len(set(targets.values())) != len(targets):
        raise ValueError("Two old objects would be copied to the same key.")
    missing = sorted(key for key, target in targets.items() if target not in new)
    different = sorted(
        key
        for key, target in targets.items()
        if target in new and new[target] != old[key]
    )
    return missing, different


def migrate(client, bucket: str, copy: bool) -> bool:
    """Reports, optionally copies, and tells whether every object has its copy."""
    old = {}
    for prefix in OLD_PREFIXES:
        old.update(list_objects(client, bucket, prefix))
    missing, different = compare(old, list_objects(client, bucket, NEW_PREFIX))
    size = sum(item[0] for item in old.values())
    print(f"Old layout: {len(old)} objects, {size} bytes.")
    print(f"Without a copy: {len(missing)}. Differing copy: {len(different)}.")

    if copy and (missing or different):

        def copy_one(key: str) -> None:
            client.copy_object(
                Bucket=bucket,
                Key=new_key(key),
                CopySource={"Bucket": bucket, "Key": key},
            )

        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            # list() raises the first failed copy.
            list(executor.map(copy_one, missing + different))
        missing, different = compare(old, list_objects(client, bucket, NEW_PREFIX))
        print(f"After copying, without a copy: {len(missing)}.")
        print(f"After copying, differing copy: {len(different)}.")

    for key in (missing + different)[:5]:
        print(f"  e.g. {key} -> {new_key(key)}")
    return not (missing or different)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--copy", action="store_true", help="Copy the objects.")
    arguments = parser.parse_args()
    load_env()
    complete = migrate(
        boto3.client("s3"), os.environ["AWS_S3_LANDING_BUCKET_NAME"], arguments.copy
    )
    sys.exit(0 if complete else 1)


if __name__ == "__main__":
    main()
