"""Compatibility tests against the current Music Assistant model package."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from music_assistant_models.enums import ContentType, MediaType, StreamType

PROVIDER_ROOT = Path(__file__).parents[1] / "provider"
sys.path.insert(0, str(PROVIDER_ROOT))


class DummyMusicProvider:
    """Small stand-in that keeps provider model tests independent of the MA server."""


music_assistant = types.ModuleType("music_assistant")
music_assistant.__path__ = []
constants_module = types.ModuleType("music_assistant.constants")
constants_module.CONF_ENTRY_UNOFFICIAL_PROVIDER = object()
models_module = types.ModuleType("music_assistant.models")
models_module.__path__ = []
music_provider_module = types.ModuleType("music_assistant.models.music_provider")
music_provider_module.MusicProvider = DummyMusicProvider

sys.modules["music_assistant"] = music_assistant
sys.modules["music_assistant.constants"] = constants_module
sys.modules["music_assistant.models"] = models_module
sys.modules["music_assistant.models.music_provider"] = music_provider_module

from simpmusic import SimpMusicProvider, get_config_entries
from simpmusic.bridge_client import (
    BridgeArtist,
    BridgeStream,
    BridgeTrack,
    SimpMusicBridgeError,
)
from simpmusic.cache import CacheManager, CacheTrackMetadata, ProcessResult


class FakeBridgeClient:
    """Return one deterministic stream result."""

    def __init__(self) -> None:
        self.stream_calls = 0
        self.search_calls = 0
        self.fail_search = False
        self.track = BridgeTrack(
            id="BEO86-RwjZk",
            title="The Wheels On The Bus",
            artists=(BridgeArtist("artist-1", "Super Simple Songs"),),
            album="Classroom Songs",
            album_id="album-1",
            duration_seconds=148,
        )

    async def get_stream(self, _track_id: str) -> BridgeStream:
        self.stream_calls += 1
        return BridgeStream(
            url="https://stream.example/audio",
            mime_type="audio/webm; codecs=opus",
            bitrate=152_000,
            sample_rate=48_000,
            channels=2,
            expires_at=4_102_444_800,
        )

    async def get_track(self, _track_id: str) -> BridgeTrack:
        return self.track

    async def search(self, _query: str, limit: int = 5) -> list[BridgeTrack]:
        self.search_calls += 1
        if self.fail_search:
            raise SimpMusicBridgeError("bridge offline")
        return [self.track][:limit]


class FakeInitBridgeClient:
    """Capture provider initialization without making a network request."""

    def __init__(
        self, _session: object, *, base_url: str, api_token: str | None
    ) -> None:
        self.base_url = base_url
        self.api_token = api_token

    async def health(self) -> dict[str, str]:
        return {
            "service": "simpmusic-bridge",
            "simpmusic_core_commit": "test-revision",
        }


class FakeProviderConfig:
    """Match Music Assistant's ProviderConfig.get_value contract."""

    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    def get_value(self, key: str, default: object = None) -> object:
        return self.values.get(key, default)


class FakeMass:
    """Capture MA background tasks while running them on the test loop."""

    def __init__(self) -> None:
        self.tasks: list[asyncio.Task[None]] = []

    def create_task(self, coroutine: object) -> asyncio.Task[None]:
        task = asyncio.create_task(coroutine)
        self.tasks.append(task)
        return task


class FakeMediaTools:
    """Stand in for ffprobe and ffmpeg."""

    async def __call__(self, command: list[str]) -> ProcessResult:
        if command[0] == "ffprobe":
            return ProcessResult(
                0,
                json.dumps(
                    {"streams": [{"codec_type": "audio", "codec_name": "opus"}]}
                ).encode(),
            )
        source = Path(command[command.index("-i") + 1])
        Path(command[-1]).write_bytes(b"OggS" + source.read_bytes())
        return ProcessResult(0)


async def fake_download(
    _url: str, destination: Path, _expected_length: int | None
) -> int:
    destination.write_bytes(b"remote-audio")
    return len(b"remote-audio")


class SimpMusicProviderModelTests(unittest.IsolatedAsyncioTestCase):
    """Exercise the MA objects created at the provider boundary."""

    def setUp(self) -> None:
        self.provider = SimpMusicProvider()
        self.provider.instance_id = "simpmusic--test"
        self.provider.domain = "simpmusic"
        self.provider._client = FakeBridgeClient()
        self.provider._cache = None
        self.provider._known_tracks = {}
        self.provider._remote_fallback = True
        self.provider.logger = logging.getLogger("simpmusic-test")

    def test_parse_track_builds_valid_music_assistant_model(self) -> None:
        source = BridgeTrack(
            id="BEO86-RwjZk",
            title="The Wheels On The Bus",
            artists=(BridgeArtist("artist-1", "Super Simple Songs"),),
            album="Classroom Songs",
            album_id="album-1",
            duration_seconds=148,
            thumbnail_url="https://img.example/cover.jpg",
        )

        track = self.provider._parse_track(source)

        self.assertEqual(track.item_id, source.id)
        self.assertEqual(track.duration, 148)
        self.assertEqual(track.artists[0].name, "Super Simple Songs")
        self.assertEqual(track.album.name, "Classroom Songs")
        self.assertEqual(track.metadata.images[0].path, source.thumbnail_url)

    async def test_stream_details_match_music_assistant_contract(self) -> None:
        details = await self.provider.get_stream_details("BEO86-RwjZk", MediaType.TRACK)

        self.assertEqual(details.stream_type, StreamType.HTTP)
        self.assertEqual(details.audio_format.content_type, ContentType.OPUS)
        self.assertEqual(details.audio_format.sample_rate, 48_000)
        self.assertEqual(details.audio_format.bit_rate, 152)
        self.assertGreater(details.expiration or 0, 0)

    async def test_track_relations_can_be_refetched_for_queue_expansion(self) -> None:
        track = await self.provider.get_track("BEO86-RwjZk")

        album = await self.provider.get_album(track.album.item_id)
        artist = await self.provider.get_artist(track.artists[0].item_id)

        self.assertEqual(album.name, "Classroom Songs")
        self.assertEqual(album.artists[0].name, "Super Simple Songs")
        self.assertEqual(artist.name, "Super Simple Songs")

    async def test_async_init_reads_persisted_provider_config(self) -> None:
        self.provider.mass = types.SimpleNamespace(http_session=object())
        self.provider.config = FakeProviderConfig(
            {
                "bridge_url": "http://bridge.example:8098",
                "api_token": "test-token",
                "cache_enabled": False,
                "remote_fallback": True,
            }
        )

        with patch("simpmusic.SimpMusicBridgeClient", FakeInitBridgeClient):
            await self.provider.handle_async_init()

        self.assertEqual(self.provider._client.base_url, "http://bridge.example:8098")
        self.assertEqual(self.provider._client.api_token, "test-token")
        self.assertFalse(self.provider._cache_enabled)
        self.assertTrue(self.provider._remote_fallback)

    async def test_cache_provider_settings_are_exposed(self) -> None:
        entries = await self.provider.get_config_entries()
        keys = {getattr(entry, "key", None) for entry in entries}

        self.assertTrue(
            {
                "cache_enabled",
                "cache_root",
                "download_concurrency",
                "minimum_free_space_mb",
                "remote_fallback",
            }.issubset(keys)
        )

    async def test_module_exposes_music_assistant_config_contract(self) -> None:
        entries = await get_config_entries(None)
        keys = {getattr(entry, "key", None) for entry in entries}

        self.assertTrue(
            {
                "bridge_url",
                "api_token",
                "cache_enabled",
                "cache_root",
                "download_concurrency",
                "minimum_free_space_mb",
                "remote_fallback",
            }.issubset(keys)
        )
        self.assertTrue(all(getattr(entry, "label", None) for entry in entries[1:]))
        cache_root = next(
            entry for entry in entries if getattr(entry, "key", None) == "cache_root"
        )
        self.assertEqual(cache_root.default_value, "/media/simpmusic_cache")


class SimpMusicProviderCacheTests(unittest.IsolatedAsyncioTestCase):
    """Exercise local-first provider behavior and background task deduplication."""

    async def asyncSetUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / "cache"
        root.mkdir()
        self.cache = CacheManager(
            root,
            downloader=fake_download,
            process_runner=FakeMediaTools(),
        )
        await self.cache.start()
        self.bridge = FakeBridgeClient()
        self.mass = FakeMass()
        self.provider = SimpMusicProvider()
        self.provider.instance_id = "simpmusic--test"
        self.provider.domain = "simpmusic"
        self.provider._client = self.bridge
        self.provider._cache = self.cache
        self.provider._cache_enabled = True
        self.provider._remote_fallback = True
        self.provider._known_tracks = {self.bridge.track.id: self.bridge.track}
        self.provider.mass = self.mass
        self.provider.logger = logging.getLogger("simpmusic-cache-test")
        self.metadata = CacheTrackMetadata.from_bridge_track(self.bridge.track)
        self.cache_stream = BridgeStream(
            url="https://stream.example/audio",
            mime_type="audio/webm; codecs=opus",
            content_length=len(b"remote-audio"),
        )

    async def _publish(self) -> None:
        await self.cache.download_and_publish(self.metadata, self.cache_stream)

    async def test_cache_hit_returns_local_file_without_bridge_resolution(self) -> None:
        await self._publish()

        details = await self.provider.get_stream_details(
            self.bridge.track.id, MediaType.TRACK
        )

        self.assertEqual(details.stream_type, StreamType.LOCAL_FILE)
        self.assertTrue(Path(details.path).is_file())
        self.assertEqual(self.bridge.stream_calls, 0)

    async def test_cold_miss_returns_http_and_schedules_one_background_job(
        self,
    ) -> None:
        release = asyncio.Event()

        async def blocked_download(
            _url: str, destination: Path, _expected_length: int | None
        ) -> int:
            await release.wait()
            destination.write_bytes(b"remote-audio")
            return len(b"remote-audio")

        self.cache._downloader = blocked_download

        details = await self.provider.get_stream_details(
            self.bridge.track.id, MediaType.TRACK
        )

        self.assertEqual(details.stream_type, StreamType.HTTP)
        self.assertEqual(len(self.mass.tasks), 1)
        self.assertIn(self.bridge.track.id, self.cache.active_downloads)
        release.set()
        await asyncio.gather(*self.mass.tasks)
        self.assertIsNotNone(self.cache.get(self.bridge.track.id))

    async def test_duplicate_inflight_request_uses_fresh_remote_without_second_job(
        self,
    ) -> None:
        self.assertTrue(self.cache.mark_scheduled(self.bridge.track.id))

        details = await self.provider.get_stream_details(
            self.bridge.track.id, MediaType.TRACK
        )

        self.assertEqual(details.stream_type, StreamType.HTTP)
        self.assertEqual(self.bridge.stream_calls, 1)
        self.assertEqual(self.mass.tasks, [])
        self.cache.cancel_scheduled(self.bridge.track.id)

    async def test_local_search_survives_bridge_outage(self) -> None:
        await self._publish()
        self.bridge.fail_search = True

        results = await self.provider.search(
            "wheels super simple", [MediaType.TRACK], limit=5
        )

        self.assertEqual(
            [track.item_id for track in results.tracks], [self.bridge.track.id]
        )
        self.assertEqual(self.bridge.search_calls, 1)

    async def test_remote_ranking_wins_over_cached_exact_title_collision(self) -> None:
        cached_track = BridgeTrack(
            id="8GgpY2WZkdU",
            title="Wheels on the Bus",
            artists=(BridgeArtist("artist-2", "Melanie Martinez"),),
            album="K-12",
            album_id="album-2",
            duration_seconds=221,
        )
        await self.cache.download_and_publish(
            CacheTrackMetadata.from_bridge_track(cached_track), self.cache_stream
        )

        results = await self.provider.search(
            "wheels on the bus", [MediaType.TRACK], limit=5
        )

        self.assertEqual(
            [track.item_id for track in results.tracks],
            [self.bridge.track.id, cached_track.id],
        )

    async def test_nas_outage_preserves_remote_playback_when_configured(self) -> None:
        self.cache.root.rename(self.cache.root.with_name("cache-offline"))

        details = await self.provider.get_stream_details(
            self.bridge.track.id, MediaType.TRACK
        )

        self.assertEqual(details.stream_type, StreamType.HTTP)
        self.assertEqual(self.bridge.stream_calls, 1)
        self.assertEqual(self.mass.tasks, [])


if __name__ == "__main__":
    unittest.main()
