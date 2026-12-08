"""Resolve the published installer, its CDN mirror and allowed Velopack files."""

import logging
import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, ValidationError, field_validator


logger = logging.getLogger(__name__)
_REPOSITORY = Path(__file__).resolve().parents[2]
_PREVIEW_ZIPS = (
    ("1.6.0-W Preview 31", "AwesomeSchedule-NativeDemo-1.6.0-W-preview31-win-x64.zip"),
    ("1.6.0-W Preview 30", "AwesomeInterview-NativeDemo-1.6.0-W-preview30-win-x64.zip"),
)
_INSTALLER_NAME = r"^Awesome(?:Interview|Schedule)[A-Za-z0-9.-]*\.(?:zip|exe)$"
_UPDATE_NAME = re.compile(r"(?:releases\.win\.json(?:\.sig)?|AwesomeInterviewWindows-[A-Za-z0-9.-]+-(?:full|delta)\.nupkg)")


def _https_address(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        parsed = None
    if (parsed is None or parsed.scheme != "https" or not parsed.netloc or parsed.username
            or parsed.password or parsed.fragment or any(character.isspace() for character in value)):
        logger.warning("Ignoring a Windows release address that is not plain HTTPS")
        return None
    return value


class WindowsDirectoryInstaller(BaseModel):
    filename: str = Field(max_length=160, pattern=r"^AwesomeSchedule-Windows-[A-Za-z0-9.-]+-x64\.msi$")
    sha256: str = Field(pattern=r"^[0-9A-Fa-f]{64}$")
    url: str | None = Field(default=None, max_length=2048)

    _check_address = field_validator("url")(_https_address)


class WindowsGithubDownload(BaseModel):
    """A public GitHub Release asset: either the Setup EXE or a ZIP wrapping it."""

    tag: str = Field(max_length=100, pattern=r"^windows-v[0-9][A-Za-z0-9.-]*$")
    filename: str = Field(max_length=160, pattern=r"^AwesomeSchedule-Windows-[A-Za-z0-9.-]+-x64\.(?:zip|exe)$")
    sha256: str = Field(pattern=r"^[0-9A-Fa-f]{64}$")

    @property
    def url(self) -> str:
        return f"https://github.com/a-big-fish/awesome-schedule/releases/download/{self.tag}/{self.filename}"

    @property
    def is_executable(self) -> bool:
        return self.filename.lower().endswith(".exe")

    @property
    def label(self) -> str:
        return "EXE" if self.is_executable else "ZIP"


# Backwards-compatible name for imports written before the mirror accepted EXE files.
WindowsZipDownload = WindowsGithubDownload


class WindowsSigning(BaseModel):
    """Publishing trust status, shown while the installer is not code-signed."""

    status: Literal["pending", "unsigned", "signed"] = "pending"
    note: str | None = Field(default=None, max_length=600)
    planned: str | None = Field(default=None, max_length=80)


class WindowsRelease(BaseModel):
    """Public metadata for the current Windows installer.

    Distribution tiers:
    1. `url` - Cloudflare R2 (or another HTTPS CDN), the primary download;
    2. the local file in `windows_release_dir`, served by this app;
    3. `github_file` - the GitHub release asset, offered as a manual mirror.

    `github_zip` is the legacy manifest key; both are accepted, and the page
    prefers the EXE when the asset is an executable.
    """

    version: str = Field(min_length=1, max_length=72)
    filename: str = Field(max_length=160, pattern=_INSTALLER_NAME)
    sha256: str = Field(pattern=r"^[0-9A-Fa-f]{64}$")
    size: int | None = None
    url: str | None = Field(default=None, max_length=2048)
    notes: list[str] = Field(default_factory=list, max_length=12)
    signing: WindowsSigning | None = None
    github_file: WindowsGithubDownload | None = None
    directory_installer: WindowsDirectoryInstaller | None = None
    github_zip: WindowsGithubDownload | None = None

    @property
    def github_mirror(self) -> WindowsGithubDownload | None:
        return self.github_file or self.github_zip

    _check_address = field_validator("url")(_https_address)

    @field_validator("size", mode="before")
    @classmethod
    def _optional_size(cls, value: object) -> int | None:
        if value in (None, ""):
            return None
        try:
            size = int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            logger.warning("Ignoring a Windows release size that is not an integer")
            return None
        return size if 0 <= size <= 8 * 1024 * 1024 * 1024 else None


def _file_in(root: Path, filename: str) -> Path | None:
    try:
        directory = root.resolve()
        path = (directory / filename).resolve()
    except (OSError, RuntimeError):
        return None
    return path if path.parent == directory and path.is_file() else None


def current_windows_release(root: Path, *, allow_bundled_preview: bool) -> tuple[WindowsRelease, Path | None] | None:
    """Load a deployment release, or the existing preview ZIP in a checkout.

    The manifest may publish only an external CDN URL, in which case the local
    installer is optional and the returned path is ``None``.
    """
    manifest = _file_in(root, "release.json")
    if manifest is not None:
        try:
            with manifest.open("rb") as source:
                metadata = WindowsRelease.model_validate_json(source.read(64 * 1024 + 1))
            path = _file_in(root, metadata.filename)
            if path is not None:
                return metadata, path
            if metadata.url:
                logger.info("Windows download manifest serves the installer from a CDN")
                return metadata, None
            logger.warning("Windows download manifest references a missing installer")
        except (OSError, ValidationError):
            logger.warning("Windows download manifest could not be read")
    if not allow_bundled_preview:
        return None

    artifacts = _REPOSITORY / "windows" / "artifacts"
    for version, filename in _PREVIEW_ZIPS:
        package = _file_in(artifacts, filename)
        checksum = _file_in(artifacts, filename + ".sha256")
        if package and checksum:
            try:
                return WindowsRelease(
                    version=version, filename=package.name,
                    sha256=checksum.read_text(encoding="ascii").split()[0],
                ), package
            except (OSError, UnicodeError, IndexError, ValidationError):
                logger.warning("Windows preview checksum could not be read for %s", version)
    return None


def update_file(root: Path, filename: str) -> Path | None:
    """Return only feed, signature, and update package files from the release directory."""
    if _UPDATE_NAME.fullmatch(filename):
        return _file_in(root, filename)
    return None
