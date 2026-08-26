"""Contract tests for the Python side of the SimpMusic bridge."""

from __future__ import annotations

import sys
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any, Self

CLIENT_PATH = Path(__file__).parents[1] / "provider" / "simpmusic" / "bridge_client.py"
CLIENT_SPEC = spec_from_file_location("simpmusic_bridge_client", CLIENT_PATH)
assert CLIENT_SPEC is not None and CLIENT_SPEC.loader is not None
CLIENT_MODULE = module_from_spec(CLIENT_SPEC)
sys.modules[CLIENT_SPEC.name] = CLIENT_MODULE
CLIENT_SPEC.loader.exec_module(CLIENT_MODULE)

SimpMusicBridgeAuthenticationError = CLIENT_MODULE.SimpMusicBridgeAuthenticationError
SimpMusicBridgeClient = CLIENT_MODULE.SimpMusicBridgeClient
SimpMusicBridgeError = CLIENT_MODULE.SimpMusicBridgeError


class FakeResponse:
    """Minimal aiohttp response context manager for contract tests."""

    def __init__(self, status: int, payload: Any, text: str = "") -> None:
        self.status = status
        self._payload = payload
        self._text = text

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def json(self) -> Any:
        return self._payload

    async def text(self) -> str:
        return self._text


class FakeSession:
    """Record calls and return queued responses."""

    def __init__(self, *responses: FakeResponse) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append({"url": url, **kwargs})
        return self.responses.pop(0)


class SimpMusicBridgeClientTests(unittest.IsolatedAsyncioTestCase):
    """Verify validation, authentication, and stream-expiry behavior."""

    async def test_search_parses_tracks_and_clamps_limit(self) -> None:
        session = FakeSession(
            FakeResponse(
                200,
                {
                    "tracks": [
                        {
                            "id": "abc123",
                            "title": "Wheels on the Bus",
                            "artists": [{"id": "artist-1", "name": "Nursery Rhymes"}],
                            "duration_seconds": 143,
                            "thumbnail_url": "https://img.example/abc123.jpg",
                        }
                    ]
                },
            )
        )
        client = SimpMusicBridgeClient(session, "http://bridge:8098/", "secret")

        tracks = await client.search("Wheels on the Bus", limit=500)

        self.assertEqual(tracks[0].id, "abc123")
        self.assertEqual(tracks[0].artists[0].name, "Nursery Rhymes")
        self.assertEqual(session.calls[0]["params"]["limit"], "50")
        self.assertEqual(session.calls[0]["headers"]["Authorization"], "Bearer secret")

    async def test_stream_parses_iso_expiration_and_numeric_strings(self) -> None:
        session = FakeSession(
            FakeResponse(
                200,
                {
                    "url": "https://stream.example/audio",
                    "mime_type": "audio/webm; codecs=opus",
                    "bitrate": "128000",
                    "sample_rate": "48000",
                    "channels": 2,
                    "expires_at": "2030-01-01T00:00:00Z",
                },
            )
        )
        stream = await SimpMusicBridgeClient(session, "http://bridge:8098").get_stream(
            "id/with spaces"
        )

        self.assertEqual(stream.bitrate, 128000)
        self.assertEqual(stream.sample_rate, 48000)
        self.assertEqual(stream.expires_at, 1893456000)
        self.assertTrue(session.calls[0]["url"].endswith("/id%2Fwith%20spaces/stream"))

    async def test_authentication_error_is_distinct(self) -> None:
        session = FakeSession(FakeResponse(401, {"error": "invalid bearer token"}))
        client = SimpMusicBridgeClient(session, "http://bridge:8098", "wrong")

        with self.assertRaises(SimpMusicBridgeAuthenticationError):
            await client.health()

    async def test_malformed_track_is_rejected_at_boundary(self) -> None:
        session = FakeSession(
            FakeResponse(200, {"tracks": [{"id": "abc", "title": "Missing artists"}]})
        )
        client = SimpMusicBridgeClient(session, "http://bridge:8098")

        with self.assertRaisesRegex(SimpMusicBridgeError, "artists"):
            await client.search("broken")


if __name__ == "__main__":
    unittest.main()
