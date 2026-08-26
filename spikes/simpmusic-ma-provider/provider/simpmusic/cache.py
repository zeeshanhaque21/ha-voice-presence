"""Persistent read-through cache for the SimpMusic provider."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import time
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from .bridge_client import BridgeArtist, BridgeStream, BridgeTrack

SCHEMA_VERSION = 1
STALE_PARTIAL_AGE_SECONDS = 24 * 60 * 60
CHUNK_SIZE = 256 * 1024


class CacheUnavailableError(RuntimeError):
    """The configured cache cannot safely accept a download."""


class CacheValidationError(RuntimeError):
    """Downloaded bytes are incomplete or are not valid audio."""


@dataclass(frozen=True, slots=True)
class CacheTrackMetadata:
    """Stable metadata needed to publish and reconstruct one track."""

    video_id: str
    title: str
    artists: tuple[str, ...]
    album: str | None
    duration: int | None

    @classmethod
    def from_bridge_track(cls, track: BridgeTrack) -> CacheTrackMetadata:
        """Build cache metadata from a bridge search or lookup result."""
        return cls(
            video_id=track.id,
            title=track.title,
            artists=tuple(artist.name for artist in track.artists),
            album=track.album,
            duration=track.duration_seconds,
        )


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """A completed cache record loaded from a sidecar commit marker."""

    schema_version: int
    video_id: str
    relative_audio_path: str
    title: str
    artists: tuple[str, ...]
    album: str
    duration: int | None
    mime_type: str
    byte_size: int
    sha256: str
    completed_at: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CacheEntry:
        """Parse a sidecar and reject incomplete or unsupported records."""
        required = {
            "schema_version",
            "video_id",
            "relative_audio_path",
            "title",
            "artists",
            "album",
            "duration",
            "mime_type",
            "byte_size",
            "sha256",
            "completed_at",
        }
        if required - payload.keys():
            raise ValueError("sidecar is missing required fields")
        if payload["schema_version"] != SCHEMA_VERSION:
            raise ValueError("unsupported cache sidecar schema")
        artists = payload["artists"]
        if not isinstance(artists, list) or not all(
            isinstance(value, str) and value for value in artists
        ):
            raise ValueError("sidecar artists must be non-empty strings")
        entry = cls(
            schema_version=SCHEMA_VERSION,
            video_id=str(payload["video_id"]),
            relative_audio_path=str(payload["relative_audio_path"]),
            title=str(payload["title"]),
            artists=tuple(artists),
            album=str(payload["album"]),
            duration=(
                int(payload["duration"]) if payload["duration"] is not None else None
            ),
            mime_type=str(payload["mime_type"]),
            byte_size=int(payload["byte_size"]),
            sha256=str(payload["sha256"]),
            completed_at=str(payload["completed_at"]),
        )
        if not entry.video_id or entry.byte_size <= 0 or len(entry.sha256) != 64:
            raise ValueError("sidecar contains invalid values")
        return entry

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe sidecar without transient source credentials."""
        payload = asdict(self)
        payload["artists"] = list(self.artists)
        return payload

    def to_bridge_track(self) -> BridgeTrack:
        """Adapt cached metadata to the provider's existing track boundary."""
        return BridgeTrack(
            id=self.video_id,
            title=self.title,
            artists=tuple(
                BridgeArtist(id=f"cached-artist-{index}", name=name)
                for index, name in enumerate(self.artists)
            ),
            album=self.album,
            album_id=f"cached-album-{_normalize(self.album)}",
            duration_seconds=self.duration,
        )


@dataclass(frozen=True, slots=True)
class ProcessResult:
    """Small subprocess result shared by the real and fake runners."""

    returncode: int
    stdout: bytes = b""
    stderr: bytes = b""


class ProcessRunner(Protocol):
    """Run one ffprobe or ffmpeg process."""

    async def __call__(self, command: list[str]) -> ProcessResult: ...


class Downloader(Protocol):
    """Stream one remote object to a partial path and return bytes written."""

    async def __call__(
        self, url: str, destination: Path, expected_length: int | None
    ) -> int: ...


class CacheManager:
    """Own cache indexing, validation, and atomic publication."""

    def __init__(
        self,
        root: Path,
        *,
        session: Any | None = None,
        download_concurrency: int = 1,
        minimum_free_bytes: int = 0,
        downloader: Downloader | None = None,
        process_runner: ProcessRunner | None = None,
        disk_usage: Callable[[Path], Any] = shutil.disk_usage,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if download_concurrency < 1:
            raise ValueError("download concurrency must be at least one")
        self.root = root
        self.tracks_root = root / "tracks"
        self.partial_root = root / "_partial"
        self.minimum_free_bytes = minimum_free_bytes
        self._session = session
        self._downloader = downloader or self._download_stream
        self._process_runner = process_runner or _run_process
        self._disk_usage = disk_usage
        self._clock = clock
        self._semaphore = asyncio.Semaphore(download_concurrency)
        self._index: dict[str, CacheEntry] = {}
        self._active: set[str] = set()

    @property
    def active_downloads(self) -> frozenset[str]:
        """Return video IDs with scheduled or running jobs."""
        return frozenset(self._active)

    def mark_scheduled(self, video_id: str) -> bool:
        """Atomically reserve a video ID before handing its job to MA."""
        if video_id in self._active:
            return False
        self._active.add(video_id)
        return True

    def cancel_scheduled(self, video_id: str) -> None:
        """Release a reservation when task creation itself fails."""
        self._active.discard(video_id)

    async def start(self) -> tuple[int, int]:
        """Validate the mounted cache, clean partials, and return total/free bytes."""
        capacity = self._ensure_available(create_children=True)
        self._probe_writable_root()
        self._cleanup_stale_partials()
        self.rebuild_index()
        return capacity

    def rebuild_index(self) -> None:
        """Reconstruct completed entries using sidecars as commit markers."""
        rebuilt: dict[str, CacheEntry] = {}
        if not self.tracks_root.is_dir():
            self._index = rebuilt
            return
        for sidecar_path in self.tracks_root.rglob("*.json"):
            try:
                payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
                entry = CacheEntry.from_dict(payload)
                if self._entry_is_valid(entry):
                    rebuilt[entry.video_id] = entry
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                continue
        self._index = rebuilt

    def get(self, video_id: str) -> CacheEntry | None:
        """Return a completed entry only while its audio still passes size checks."""
        entry = self._index.get(video_id)
        if entry is None:
            return None
        if not self._entry_is_valid(entry):
            self._index.pop(video_id, None)
            return None
        return entry

    def absolute_path(self, entry: CacheEntry) -> Path:
        """Resolve a recorded relative path without allowing traversal."""
        relative_path = Path(entry.relative_audio_path)
        if relative_path.is_absolute():
            raise ValueError("cache sidecar audio path must be relative")
        candidate = (self.root / relative_path).resolve()
        root = self.root.resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("cache sidecar path escapes cache root")
        return candidate

    def search(self, query: str, limit: int) -> list[CacheEntry]:
        """Return normalized title and artist matches from completed entries."""
        tokens = _normalize(query).split()
        if not tokens or limit <= 0:
            return []
        matches: list[tuple[int, CacheEntry]] = []
        for entry in tuple(self._index.values()):
            if self.get(entry.video_id) is None:
                continue
            title = _normalize(entry.title)
            artists = _normalize(" ".join(entry.artists))
            haystack = f"{title} {artists}"
            if all(token in haystack for token in tokens):
                score = 0 if " ".join(tokens) == title else 1
                matches.append((score, entry))
        matches.sort(key=lambda item: (item[0], item[1].title.casefold()))
        return [entry for _, entry in matches[:limit]]

    def readiness_error(self) -> str | None:
        """Describe why a new cache write is unsafe, if anything."""
        try:
            self._ensure_available(create_children=False)
        except CacheUnavailableError as err:
            return str(err)
        return None

    async def download_and_publish(
        self,
        metadata: CacheTrackMetadata,
        stream: BridgeStream,
        *,
        reserved: bool = False,
    ) -> CacheEntry:
        """Stream, validate, remux, tag, and atomically publish one track."""
        if not reserved and not self.mark_scheduled(metadata.video_id):
            existing = self.get(metadata.video_id)
            if existing is not None:
                return existing
            raise RuntimeError("download is already active")
        token = uuid.uuid4().hex
        safe_id = _sanitize_component(metadata.video_id, fallback="unknown")
        download_path = self.partial_root / f"{safe_id}-{token}.download.part"
        remux_path = self.partial_root / f"{safe_id}-{token}.remux.part"
        sidecar_temp = self.partial_root / f"{safe_id}-{token}.json.part"
        final_audio: Path | None = None
        final_sidecar: Path | None = None
        audio_replaced = False
        committed = False
        try:
            async with self._semaphore:
                self._ensure_available(create_children=False)
                byte_count = await self._downloader(
                    stream.url, download_path, stream.content_length
                )
                if (
                    stream.content_length is not None
                    and byte_count != stream.content_length
                ):
                    raise CacheValidationError(
                        f"downloaded {byte_count} bytes, expected {stream.content_length}"
                    )
                await self._validate_audio(download_path)
                await self._remux(download_path, remux_path, metadata)
                _fsync_file(remux_path)

                artist = metadata.artists[0] if metadata.artists else "Unknown Artist"
                album = metadata.album or "Singles"
                relative_audio = (
                    Path("tracks")
                    / _sanitize_component(artist, fallback="Unknown Artist")
                    / _sanitize_component(album, fallback="Singles")
                    / (
                        f"{_sanitize_component(metadata.title, fallback='Untitled')} "
                        f"[ytm-{safe_id}].opus"
                    )
                )
                final_audio = self.root / relative_audio
                final_sidecar = final_audio.with_suffix(final_audio.suffix + ".json")
                final_audio.parent.mkdir(parents=True, exist_ok=True)

                byte_size, digest = _size_and_sha256(remux_path)
                entry = CacheEntry(
                    schema_version=SCHEMA_VERSION,
                    video_id=metadata.video_id,
                    relative_audio_path=relative_audio.as_posix(),
                    title=metadata.title,
                    artists=metadata.artists or ("Unknown Artist",),
                    album=album,
                    duration=metadata.duration,
                    mime_type="audio/ogg; codecs=opus",
                    byte_size=byte_size,
                    sha256=digest,
                    completed_at=datetime.now(UTC).isoformat(),
                )
                _write_json_fsynced(sidecar_temp, entry.to_dict())
                os.replace(remux_path, final_audio)
                audio_replaced = True
                _fsync_directory(final_audio.parent)
                os.replace(sidecar_temp, final_sidecar)
                _fsync_directory(final_sidecar.parent)
                self._index[entry.video_id] = entry
                committed = True
                return entry
        except BaseException:
            if audio_replaced and not committed:
                if final_sidecar is not None:
                    final_sidecar.unlink(missing_ok=True)
                if final_audio is not None:
                    final_audio.unlink(missing_ok=True)
            raise
        finally:
            for partial in (download_path, remux_path, sidecar_temp):
                partial.unlink(missing_ok=True)
            self._active.discard(metadata.video_id)

    def _ensure_available(self, *, create_children: bool) -> tuple[int, int]:
        if not self.root.is_dir():
            raise CacheUnavailableError(f"cache root is unavailable: {self.root}")
        if not os.access(self.root, os.W_OK):
            raise CacheUnavailableError(f"cache root is not writable: {self.root}")
        if create_children:
            try:
                self.tracks_root.mkdir(parents=True, exist_ok=True)
                self.partial_root.mkdir(parents=True, exist_ok=True)
            except OSError as err:
                raise CacheUnavailableError(
                    f"cannot create cache working directories: {err}"
                ) from err
        elif not self.partial_root.is_dir() or not self.tracks_root.is_dir():
            raise CacheUnavailableError("cache working directories are unavailable")
        try:
            usage = self._disk_usage(self.root)
            total = int(getattr(usage, "total", 0))
            free = int(usage.free)
        except OSError as err:
            raise CacheUnavailableError(
                f"cannot inspect cache free space: {err}"
            ) from err
        if free < self.minimum_free_bytes:
            raise CacheUnavailableError(
                f"cache has {free} free bytes, needs {self.minimum_free_bytes}"
            )
        return total, free

    def _probe_writable_root(self) -> None:
        """Prove the mounted root supports durable writes and atomic renames."""
        token = uuid.uuid4().hex
        partial = self.root / f".simpmusic-write-probe-{token}.part"
        published = self.root / f".simpmusic-write-probe-{token}"
        try:
            with partial.open("xb") as output:
                output.write(b"simpmusic-cache-probe\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(partial, published)
            _fsync_directory(self.root)
            published.unlink()
            _fsync_directory(self.root)
        except OSError as err:
            raise CacheUnavailableError(f"cache write probe failed: {err}") from err
        finally:
            for probe_path in (partial, published):
                try:
                    probe_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _cleanup_stale_partials(self) -> None:
        cutoff = self._clock() - STALE_PARTIAL_AGE_SECONDS
        for path in self.partial_root.iterdir():
            if not path.is_file():
                continue
            try:
                belongs_to_active_job = any(
                    path.name.startswith(
                        f"{_sanitize_component(video_id, fallback='unknown')}-"
                    )
                    for video_id in self._active
                )
                if not belongs_to_active_job and path.stat().st_mtime < cutoff:
                    path.unlink()
            except FileNotFoundError:
                continue

    def _entry_is_valid(self, entry: CacheEntry) -> bool:
        try:
            audio_path = self.absolute_path(entry)
            return audio_path.is_file() and audio_path.stat().st_size == entry.byte_size
        except (OSError, ValueError):
            return False

    async def _download_stream(
        self, url: str, destination: Path, expected_length: int | None
    ) -> int:
        if self._session is None:
            raise CacheUnavailableError(
                "no HTTP session is configured for cache downloads"
            )
        bytes_written = 0
        async with self._session.get(url) as response:
            if response.status >= 400:
                raise CacheValidationError(
                    f"download failed with HTTP {response.status}"
                )
            response_length = response.content_length
            if response_length is not None:
                if expected_length is not None and response_length != expected_length:
                    raise CacheValidationError("conflicting Content-Length values")
                expected_length = response_length
            with destination.open("xb") as output:
                async for chunk in response.content.iter_chunked(CHUNK_SIZE):
                    output.write(chunk)
                    bytes_written += len(chunk)
                output.flush()
                os.fsync(output.fileno())
        if expected_length is not None and bytes_written != expected_length:
            raise CacheValidationError(
                f"downloaded {bytes_written} bytes, expected {expected_length}"
            )
        return bytes_written

    async def _validate_audio(self, path: Path) -> None:
        result = await self._process_runner(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_type,codec_name",
                "-of",
                "json",
                str(path),
            ]
        )
        if result.returncode != 0:
            raise CacheValidationError(
                f"ffprobe rejected downloaded media: {result.stderr.decode(errors='replace')}"
            )
        try:
            payload = json.loads(result.stdout)
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise CacheValidationError("ffprobe returned invalid JSON") from err
        streams = payload.get("streams")
        if not streams:
            raise CacheValidationError("download contains no audio stream")
        if streams[0].get("codec_name") != "opus":
            raise CacheValidationError("downloaded audio is not Opus")

    async def _remux(
        self, source: Path, destination: Path, metadata: CacheTrackMetadata
    ) -> None:
        artist = metadata.artists[0] if metadata.artists else "Unknown Artist"
        album = metadata.album or "Singles"
        result = await self._process_runner(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-c:a",
                "copy",
                "-metadata",
                f"TITLE={metadata.title}",
                "-metadata",
                f"ARTIST={'; '.join(metadata.artists) or artist}",
                "-metadata",
                f"ALBUMARTIST={artist}",
                "-metadata",
                f"ALBUM={album}",
                "-f",
                "ogg",
                "-y",
                str(destination),
            ]
        )
        if result.returncode != 0 or not destination.is_file():
            raise CacheValidationError(
                f"ffmpeg remux failed: {result.stderr.decode(errors='replace')}"
            )


async def _run_process(command: list[str]) -> ProcessResult:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    return ProcessResult(process.returncode, stdout, stderr)


def validate_cache_root(path: str) -> Path:
    """Require an absolute cache root beneath HAOS's media directory."""
    root = Path(path)
    if not root.is_absolute():
        raise ValueError("cache root must be absolute")
    normalized = root.resolve(strict=False)
    media_root = Path("/media")
    if normalized == media_root or not normalized.is_relative_to(media_root):
        raise ValueError("enabled cache root must be a child of /media")
    return normalized


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value).casefold()
    return " ".join(
        "".join(
            character if character.isalnum() else " " for character in decomposed
        ).split()
    )


def _sanitize_component(value: str, *, fallback: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    cleaned = "".join(
        character
        for character in normalized
        if unicodedata.category(character) not in {"So", "Sk"}
        and unicodedata.category(character)[0] != "C"
    )
    cleaned = re.sub(r"[\\/:*?\"<>|]+", " ", cleaned)
    cleaned = " ".join(cleaned.split()).strip(" .")
    if cleaned in {"", ".", ".."}:
        return fallback
    return _truncate_utf8(cleaned, 120).rstrip(" .") or fallback


def _truncate_utf8(value: str, maximum_bytes: int) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= maximum_bytes:
        return value
    return encoded[:maximum_bytes].decode("utf-8", errors="ignore")


def _size_and_sha256(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    byte_size = 0
    with path.open("rb") as source:
        while chunk := source.read(CHUNK_SIZE):
            byte_size += len(chunk)
            digest.update(chunk)
    return byte_size, digest.hexdigest()


def _write_json_fsynced(path: Path, payload: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as output:
        json.dump(payload, output, ensure_ascii=False, sort_keys=True)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())


def _fsync_file(path: Path) -> None:
    with path.open("rb") as source:
        os.fsync(source.fileno())


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
