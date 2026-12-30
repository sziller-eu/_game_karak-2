"""A local folder of runtime images and its manifest, checked before anything is served.

The folder is configured by the operator and holds ``manifest.json`` and the images it
names, side by side. Nothing else in it is ever read, and nothing is ever written. What
an image shows is not examined: only its identifier, its file and its type matter here.

A request names an identifier, never a path.
"""

from __future__ import annotations

import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from karak2.core.deployment import ConfigError

MANIFEST_NAME = "manifest.json"
MANIFEST_VERSION = 1
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_ARTWORKS = 500

_ARTWORK_ID = re.compile(r"(?=.{1,64}\Z)[a-z0-9]+(_[a-z0-9]+)*")
_REFERENCE = re.compile(r"[A-Za-z0-9_]{1,64}")
_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_TYPES: Mapping[str, str] = MappingProxyType({".png": "image/png", ".webp": "image/webp"})


class ArtworkError(ConfigError):
    """A configured artwork folder that cannot be used."""


@dataclass(frozen=True)
class Artwork:
    artwork_id: str
    tile_id: str  # an opaque reference here; the browser resolves it
    file: str
    label: str = ""


def _looks_like(data: bytes, media_type: str) -> bool:
    if media_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def _read_regular(path: Path, limit: int) -> bytes:
    """The bytes of a regular file that is not a link, up to ``limit``. Raises ``OSError``."""

    # O_NOFOLLOW refuses a link put there after start-up; O_NONBLOCK never waits on a pipe.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if path.is_symlink():
        raise OSError("links are not followed")
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise OSError("not a regular file")
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise OSError("too large")
    return data


@dataclass(frozen=True)
class ArtworkLibrary:
    root: Path
    artworks: Mapping[str, Artwork]
    missing: tuple[str, ...] = ()  # listed, but with no file at start-up

    def public_manifest(self) -> dict[str, object]:
        """What a browser is told: identifiers, references and labels. No file names."""

        return {
            "version": MANIFEST_VERSION,
            "artworks": [
                {"artwork_id": a.artwork_id, "tile_id": a.tile_id, "label": a.label}
                for a in self.artworks.values()
            ],
        }

    def read(self, artwork_id: str) -> tuple[bytes, str] | None:
        """The image and its media type, or ``None``. The file is checked again each time."""

        artwork = self.artworks.get(artwork_id)
        if artwork is None:
            return None
        media_type = _TYPES[Path(artwork.file).suffix.lower()]
        try:
            data = _read_regular(self.root / artwork.file, MAX_IMAGE_BYTES)
        except OSError:
            return None
        return (data, media_type) if _looks_like(data, media_type) else None


def load_artwork_library(folder: str) -> ArtworkLibrary:
    """Check the whole folder description. Any structural fault stops start-up."""

    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ArtworkError(f"Artwork folder does not exist: {root}")
    root = root.resolve()
    try:
        document = json.loads(_read_regular(root / MANIFEST_NAME, MAX_MANIFEST_BYTES).decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ArtworkError(f"The artwork manifest cannot be read: {exc}") from exc
    if not isinstance(document, dict) or set(document) != {"version", "artworks"}:
        raise ArtworkError("The artwork manifest holds exactly 'version' and 'artworks'.")
    if type(document["version"]) is not int or document["version"] != MANIFEST_VERSION:
        raise ArtworkError(f"Unsupported artwork manifest version; expected {MANIFEST_VERSION}.")
    entries = document["artworks"]
    if not isinstance(entries, list) or len(entries) > MAX_ARTWORKS:
        raise ArtworkError(f"'artworks' is a list of at most {MAX_ARTWORKS} entries.")

    artworks: dict[str, Artwork] = {}
    missing: list[str] = []
    for number, entry in enumerate(entries, start=1):
        artwork = _entry(number, entry)
        if artwork.artwork_id in artworks:
            raise ArtworkError(f"Artwork id used twice: {artwork.artwork_id}.")
        artworks[artwork.artwork_id] = artwork
        path = root / artwork.file
        if not path.exists() and not path.is_symlink():
            missing.append(artwork.artwork_id)
            continue
        try:
            data = _read_regular(path, MAX_IMAGE_BYTES)
        except OSError as exc:
            raise ArtworkError(f"Artwork {artwork.artwork_id}: the file cannot be used ({exc}).") from exc
        if not _looks_like(data, _TYPES[path.suffix.lower()]):
            raise ArtworkError(f"Artwork {artwork.artwork_id}: the file is not of the type its name says.")
    return ArtworkLibrary(root, MappingProxyType(artworks), tuple(missing))


def _entry(number: int, entry: object) -> Artwork:
    where = f"Artwork entry {number}"
    if not isinstance(entry, dict) or not {"artwork_id", "tile_id", "file"} <= set(entry) <= {
        "artwork_id", "tile_id", "file", "label"
    }:
        raise ArtworkError(f"{where} holds 'artwork_id', 'tile_id', 'file' and optionally 'label'.")
    if not all(isinstance(value, str) for value in entry.values()):
        raise ArtworkError(f"{where}: every value is text.")
    if not _ARTWORK_ID.fullmatch(entry["artwork_id"]):
        raise ArtworkError(f"{where}: an artwork id is lower-case letters, digits and single '_'.")
    if not _REFERENCE.fullmatch(entry["tile_id"]):
        raise ArtworkError(f"{where}: malformed reference.")
    name = entry["file"]
    if not _FILE_NAME.fullmatch(name) or Path(name).suffix.lower() not in _TYPES:
        raise ArtworkError(f"{where}: 'file' is a plain PNG or WebP file name inside the folder.")
    return Artwork(entry["artwork_id"], entry["tile_id"], name, entry.get("label", "")[:80])
