"""Compatibility tests against the current Music Assistant model package."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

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

from simpmusic import SimpMusicProvider
from simpmusic.bridge_client import (
    BridgeArtist,
    BridgeStream,
    BridgeTrack,
)


class FakeBridgeClient:
    """Return one deterministic stream result."""

    async def get_stream(self, _track_id: str) -> BridgeStream:
        return BridgeStream(
            url="https://stream.example/audio",
            mime_type="audio/webm; codecs=opus",
            bitrate=152_000,
            sample_rate=48_000,
            channels=2,
            expires_at=4_102_444_800,
        )


class SimpMusicProviderModelTests(unittest.IsolatedAsyncioTestCase):
    """Exercise the MA objects created at the provider boundary."""

    def setUp(self) -> None:
        self.provider = SimpMusicProvider()
        self.provider.instance_id = "simpmusic--test"
        self.provider.domain = "simpmusic"
        self.provider._client = FakeBridgeClient()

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


if __name__ == "__main__":
    unittest.main()
