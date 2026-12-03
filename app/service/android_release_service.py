"""Read the public Android installer from the app's update channel."""

from threading import Lock
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field


_CDN = "https://cfr2.hunaochufang.xyz/android/"
_FEED = _CDN + "latest-arm64-v8a.json"
_MAX_MANIFEST_BYTES = 32 * 1024
# Verified with apksigner for the debug certificate used by the current ARM64 channel.
_DEBUG_SIGNER_SHA256 = "f31fe67280afeaea1c791e52b742556014a1c78e9cc6601c1a02aa0e89f250e9"


class AndroidRelease(BaseModel):
    """Public metadata for a versioned APK."""

    model_config = ConfigDict(strict=True)
    schema_version: Literal[1]
    package_name: Literal["xyz.hunaochufang.awesomeinterview"]
    abi: Literal["arm64-v8a"]
    version_code: int = Field(gt=0)
    version_name: str = Field(min_length=1, max_length=128)
    filename: str = Field(max_length=180)
    size: int = Field(gt=0, le=512 * 1024 * 1024)
    min_sdk: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    signer_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @property
    def uses_debug_certificate(self) -> bool:
        """Identify the verified debug signing certificate for this channel."""
        return self.signer_sha256 == _DEBUG_SIGNER_SHA256

    @property
    def url(self) -> str:
        return _CDN + f"AwesomeSchedule-Android-{self.version_code}-{self.abi}-{self.sha256[:16]}.apk"


def _fetch_release() -> AndroidRelease | None:
    with httpx.stream("GET", _FEED, timeout=3.0, follow_redirects=False) as response:
        if response.status_code == 404:
            return None
        response.raise_for_status()
        content = bytearray()
        for chunk in response.iter_bytes(chunk_size=4096):
            if len(content) + len(chunk) > _MAX_MANIFEST_BYTES:
                raise ValueError("Android update manifest is too large")
            content.extend(chunk)
    release = AndroidRelease.model_validate_json(content)
    if release.filename != release.url.rsplit("/", 1)[-1]:
        raise ValueError("Android update filename does not match the release")
    return release


class AndroidReleaseFeed:
    """Cache the public manifest and tolerate short CDN outages."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._release: AndroidRelease | None = None
        self._retry_at = 0.0
        self._stale_at = 0.0

    def current(self) -> AndroidRelease | None:
        """Return the ARM64 release when the update channel has published one."""
        with self._lock:
            if monotonic() >= self._retry_at:
                try:
                    self._release = _fetch_release()
                except (httpx.HTTPError, ValueError):
                    self._retry_at = monotonic() + 15
                else:
                    now = monotonic()
                    self._retry_at = now + 120
                    self._stale_at = now + 24 * 60 * 60
            return self._release if monotonic() < self._stale_at else None
