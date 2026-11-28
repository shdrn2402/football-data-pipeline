import logging
from collections.abc import Mapping
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

CHUNK_BYTES = 1024 * 1024


def download_file(url: str, path: Path, timeout: tuple) -> Mapping[str, str]:
    """Streams a file to disk and returns the response headers.

    Raises:
        requests.exceptions.RequestException: If the download fails.
    """
    logger.info(f"Downloading {url}...")
    with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with path.open("wb") as file:
            for chunk in response.iter_content(CHUNK_BYTES):
                file.write(chunk)
        return response.headers
