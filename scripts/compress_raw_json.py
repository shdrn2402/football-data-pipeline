"""Copies every uncompressed raw object (data.json) to data.json.gz beside it.

A one-time migration. It deletes nothing and calls no API. Every copy is read back
and compared with its original. A copy that is not older than its original is left
as it is, so a repeated run continues where the last one stopped and never replaces
an object written by the pipeline itself.

    uv run python scripts/compress_raw_json.py            # only counts
    uv run python scripts/compress_raw_json.py --apply
    uv run python scripts/compress_raw_json.py --verify   # compares existing copies
"""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

import boto3

from football_pipeline.core.config import load_env
from football_pipeline.storage.s3 import pack_json, unpack_json

OLD_NAME = "/data.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify", action="store_true")
    options = parser.parse_args()

    load_env()
    bucket = os.environ["AWS_S3_LANDING_BUCKET_NAME"]
    s3 = boto3.client("s3")

    def read(key: str) -> bytes:
        return s3.get_object(Bucket=bucket, Key=key)["Body"].read()

    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="raw/")
    found = {item["Key"]: item for page in pages for item in page.get("Contents", [])}
    old = [key for key in found if key.endswith(OLD_NAME)]
    pending = [
        key
        for key in old
        if f"{key}.gz" not in found
        or found[f"{key}.gz"]["LastModified"] < found[key]["LastModified"]
    ]
    old_size = sum(found[key]["Size"] for key in old)
    print(f"{len(old)} uncompressed objects, {old_size / 1e6:.1f} MB.")
    print(f"{len(pending)} of them have no up-to-date copy.")

    def compare(key: str) -> tuple[int, bool]:
        """Returns the size of the copy and whether the original can be rebuilt from it."""
        body, original = read(f"{key}.gz"), read(key)
        data = unpack_json(body)
        # Text shows a changed type or order, which equal objects would hide.
        if json.dumps(data) != json.dumps(json.loads(original)):
            raise ValueError(f"{key}.gz differs from its original.")
        rebuilt = json.dumps(data, ensure_ascii=False, indent=4).encode()
        return len(body), rebuilt == original

    def copy(key: str) -> tuple[int, bool]:
        body = pack_json(json.loads(read(key)))
        s3.put_object(Bucket=bucket, Key=f"{key}.gz", Body=body)
        return compare(key)

    if options.apply:
        work, keys = copy, pending
    elif options.verify:
        # A copy newer than the original may hold a later download of the pipeline.
        work, keys = compare, [key for key in old if key not in pending]
    else:
        return
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(work, keys))
    before = sum(found[key]["Size"] for key in keys)
    after = sum(size for size, _ in results)
    print(f"{len(results)} copies match: {before / 1e6:.1f} -> {after / 1e6:.1f} MB.")
    print(f"{sum(same for _, same in results)} originals can be rebuilt byte for byte.")


if __name__ == "__main__":
    main()
