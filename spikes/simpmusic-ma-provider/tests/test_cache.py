"""Tests for the provider-owned persistent NAS cache."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PROVIDER_ROOT = Path(__file__).parents[1] / "provider"
sys.path.insert(0, str(PROVIDER_ROOT))

music_assistant = types.ModuleType("music_assistant")
music_assistant.__path__ = []
constants_module = types.ModuleType("music_assistant.constants")
constants_module.CONF_ENTRY_UNOFFICIAL_PROVIDER = object()
models_module = types.ModuleType("music_assistant.models")
models_module.__path__ = []
music_provider_module = types.ModuleType("music_assistant.models.music_provider")
music_provider_module.MusicProvider = object
sys.modules["music_assistant"] = music_assistant
sys.modules["music_assistant.constants"] = constants_module
sys.modules["music_assistant.models"] = models_module
sys.modules["music_assistant.models.music_provider"] = music_provider_module

from simpmusic.bridge_client import BridgeStream
from simpmusic.cache import (
    CacheManager,
    CacheTrackMetadata,
    CacheUnavailableError,
    CacheValidationError,
    ProcessResult,
    validate_cache_root,
)


class FakeMediaTools:
    """Validate fake audio and copy it as a deterministic Ogg stand-in."""

    def __init__(self, *, valid: bool = True) -> None:
        self.valid = valid
        self.commands: list[list[str]] = []

    async def __call__(self, command: list[str]) -> ProcessResult:
        self.commands.append(command)
        if command[0] == "ffprobe":
            streams = (
                [{"codec_type": "audio", "codec_name": "opus"}] if self.valid else []
            )
            return ProcessResult(0, json.dumps({"streams": streams}).encode())
        source = Path(command[command.index("-i") + 1])
        destination = Path(command[-1])
        destination.write_bytes(b"OggS" + source.read_bytes())
        return ProcessResult(0)


async def successful_download(
    _url: str, destination: Path, _expected_length: int | None
) -> int:
    payload = b"fake-webm-opus"
    with destination.open("xb") as output:
        for chunk in (payload[:4], payload[4:]):
            output.write(chunk)
        output.flush()
        os.fsync(output.fileno())
    return len(payload)


class CacheManagerTests(unittest.IsolatedAsyncioTestCase):
    """Prove cache failure and publication invariants without external tools."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "cache"
        self.root.mkdir()
        self.metadata = CacheTrackMetadata(
            video_id="BEO86-RwjZk",
            title="Wheels / On 😺 The Bus",
            artists=("Super Simple Songs",),
            album=None,
            duration=148,
        )
        self.stream = BridgeStream(
            url="https://private.example/expiring?token=secret",
            mime_type="audio/webm; codecs=opus",
            content_length=len(b"fake-webm-opus"),
        )

    async def _manager(self, **overrides: object) -> CacheManager:
        manager = CacheManager(
            self.root,
            downloader=overrides.pop("downloader", successful_download),
            process_runner=overrides.pop("process_runner", FakeMediaTools()),
            **overrides,
        )
        await manager.start()
        return manager

    async def test_start_probes_atomic_write_and_reports_capacity(self) -> None:
        real_replace = os.replace
        replacements: list[tuple[Path, Path]] = []

        def record_replace(source: Path, destination: Path) -> None:
            replacements.append((source, destination))
            real_replace(source, destination)

        manager = CacheManager(
            self.root,
            downloader=successful_download,
            process_runner=FakeMediaTools(),
            disk_usage=lambda _path: types.SimpleNamespace(
                total=20 * 1024 * 1024,
                free=12 * 1024 * 1024,
            ),
        )
        with patch("simpmusic.cache.os.replace", side_effect=record_replace):
            capacity = await manager.start()

        self.assertEqual(capacity, (20 * 1024 * 1024, 12 * 1024 * 1024))
        self.assertEqual(len(replacements), 1)
        self.assertEqual(replacements[0][0].parent, self.root)
        self.assertEqual(replacements[0][1].parent, self.root)
        self.assertFalse(any(self.root.glob(".simpmusic-write-probe-*")))

    async def test_failed_startup_write_probe_is_cache_unavailable(self) -> None:
        manager = CacheManager(
            self.root,
            downloader=successful_download,
            process_runner=FakeMediaTools(),
        )

        with (
            patch("simpmusic.cache.os.replace", side_effect=OSError("rename denied")),
            self.assertRaisesRegex(CacheUnavailableError, "write probe failed"),
        ):
            await manager.start()

        self.assertFalse(any(self.root.glob(".simpmusic-write-probe-*")))

    async def test_atomic_publication_writes_audio_then_sidecar_commit_marker(
        self,
    ) -> None:
        tools = FakeMediaTools()
        manager = await self._manager(process_runner=tools)

        entry = await manager.download_and_publish(self.metadata, self.stream)

        audio_path = manager.absolute_path(entry)
        sidecar_path = audio_path.with_suffix(audio_path.suffix + ".json")
        self.assertTrue(audio_path.is_file())
        self.assertTrue(sidecar_path.is_file())
        self.assertEqual(manager.get(self.metadata.video_id), entry)
        self.assertIn("Singles", entry.relative_audio_path)
        self.assertNotIn("😺", entry.relative_audio_path)
        self.assertFalse(any(manager.partial_root.iterdir()))
        serialized = sidecar_path.read_text(encoding="utf-8")
        self.assertNotIn(self.stream.url, serialized)
        self.assertNotIn("token", serialized.casefold())
        ffmpeg = next(command for command in tools.commands if command[0] == "ffmpeg")
        self.assertIn("copy", ffmpeg)
        self.assertIn("TITLE=Wheels / On 😺 The Bus", ffmpeg)
        self.assertIn("ALBUM=Singles", ffmpeg)

    async def test_interrupted_download_leaves_no_published_or_partial_file(
        self,
    ) -> None:
        async def interrupted(
            _url: str, destination: Path, _expected_length: int | None
        ) -> int:
            destination.write_bytes(b"partial")
            raise ConnectionError("connection dropped")

        manager = await self._manager(downloader=interrupted)

        with self.assertRaises(ConnectionError):
            await manager.download_and_publish(self.metadata, self.stream)

        self.assertIsNone(manager.get(self.metadata.video_id))
        self.assertFalse(any(manager.tracks_root.rglob("*.*")))
        self.assertFalse(any(manager.partial_root.iterdir()))

    async def test_sidecar_publish_failure_removes_already_renamed_audio(self) -> None:
        manager = await self._manager()
        real_replace = os.replace
        replace_calls = 0

        def fail_sidecar_replace(source: Path, destination: Path) -> None:
            nonlocal replace_calls
            replace_calls += 1
            if replace_calls == 2:
                raise OSError("simulated NAS failure")
            real_replace(source, destination)

        with (
            patch("simpmusic.cache.os.replace", side_effect=fail_sidecar_replace),
            self.assertRaises(OSError),
        ):
            await manager.download_and_publish(self.metadata, self.stream)

        self.assertFalse(any(manager.tracks_root.rglob("*.*")))
        self.assertFalse(any(manager.partial_root.iterdir()))

    async def test_invalid_media_is_not_published(self) -> None:
        manager = await self._manager(process_runner=FakeMediaTools(valid=False))

        with self.assertRaises(CacheValidationError):
            await manager.download_and_publish(self.metadata, self.stream)

        self.assertFalse(any(manager.tracks_root.rglob("*.json")))
        self.assertFalse(any(manager.partial_root.iterdir()))

    async def test_sidecar_reconstructs_index_after_restart(self) -> None:
        manager = await self._manager()
        published = await manager.download_and_publish(self.metadata, self.stream)

        restarted = await self._manager()

        self.assertEqual(restarted.get(self.metadata.video_id), published)
        self.assertEqual(
            restarted.search("wheels super simple", limit=5)[0].video_id,
            self.metadata.video_id,
        )

    async def test_low_disk_space_rejects_new_download(self) -> None:
        manager = await self._manager()
        manager.minimum_free_bytes = 100
        manager._disk_usage = lambda _path: types.SimpleNamespace(free=99)

        self.assertIn("needs 100", manager.readiness_error() or "")
        with self.assertRaises(CacheUnavailableError):
            await manager.download_and_publish(self.metadata, self.stream)

    async def test_nas_outage_is_detected_without_recreating_mount_root(self) -> None:
        manager = await self._manager()
        offline_root = self.root.with_name("cache-offline")
        self.root.rename(offline_root)

        self.assertIn("unavailable", manager.readiness_error() or "")
        with self.assertRaises(CacheUnavailableError):
            await manager.download_and_publish(self.metadata, self.stream)
        self.assertFalse(self.root.exists())

    def test_enabled_cache_root_must_be_beneath_media(self) -> None:
        with self.assertRaises(ValueError):
            validate_cache_root("/tmp/simpmusic-cache")
        self.assertEqual(
            validate_cache_root("/media/simpmusic-cache"),
            Path("/media/simpmusic-cache"),
        )


if __name__ == "__main__":
    unittest.main()
