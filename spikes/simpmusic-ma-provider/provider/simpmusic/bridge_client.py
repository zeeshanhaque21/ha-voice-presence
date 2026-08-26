"""Typed HTTP client for the SimpMusic bridge contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout


class SimpMusicBridgeError(RuntimeError):
    """Base error returned by the SimpMusic bridge client."""


class SimpMusicBridgeAuthenticationError(SimpMusicBridgeError):
    """The bridge rejected its configured bearer token."""


class SimpMusicBridgeNotFoundError(SimpMusicBridgeError):
    """The requested track does not exist."""


@dataclass(frozen=True, slots=True)
class BridgeArtist:
    """Artist metadata returned by the bridge."""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class BridgeTrack:
    """Track metadata returned by the bridge."""

    id: str
    title: str
    artists: tuple[BridgeArtist, ...]
    album: str | None = None
    album_id: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    explicit: bool = False


@dataclass(frozen=True, slots=True)
class BridgeStream:
    """Short-lived audio stream resolved by SimpMusic core."""

    url: str
    mime_type: str
    bitrate: int | None = None
    sample_rate: int | None = None
    channels: int | None = None
    content_length: int | None = None
    expires_at: int | None = None


class SimpMusicBridgeClient:
    """Call a local bridge backed by maxrave-dev/SimpMusic core."""

    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        api_token: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        normalized_url = base_url.strip().rstrip("/")
        if not normalized_url.startswith(("http://", "https://")):
            raise ValueError("bridge_url must start with http:// or https://")
        self._session = session
        self._base_url = normalized_url
        self._api_token = api_token.strip() if api_token else None
        self._timeout = ClientTimeout(total=timeout)

    async def health(self) -> dict[str, Any]:
        """Return bridge identity and upstream revision information."""
        return await self._request_json("/v1/health")

    async def search(self, query: str, limit: int = 5) -> list[BridgeTrack]:
        """Search songs through SimpMusic core."""
        payload = await self._request_json(
            "/v1/search",
            params={"query": query, "limit": str(max(1, min(limit, 50)))},
        )
        tracks = payload.get("tracks")
        if not isinstance(tracks, list):
            raise SimpMusicBridgeError(
                "Bridge search response is missing a tracks list"
            )
        return [self._parse_track(item) for item in tracks]

    async def get_track(self, track_id: str) -> BridgeTrack:
        """Fetch one track by its YouTube video ID."""
        payload = await self._request_json(f"/v1/tracks/{quote(track_id, safe='')}")
        return self._parse_track(payload)

    async def get_stream(self, track_id: str) -> BridgeStream:
        """Resolve a short-lived audio stream URL at playback time."""
        payload = await self._request_json(
            f"/v1/tracks/{quote(track_id, safe='')}/stream"
        )
        url = self._required_string(payload, "url")
        mime_type = self._required_string(payload, "mime_type")
        return BridgeStream(
            url=url,
            mime_type=mime_type,
            bitrate=self._optional_int(payload, "bitrate"),
            sample_rate=self._optional_int(payload, "sample_rate"),
            channels=self._optional_int(payload, "channels"),
            content_length=self._optional_int(payload, "content_length"),
            expires_at=self._parse_expiration(payload.get("expires_at")),
        )

    async def _request_json(
        self, path: str, params: dict[str, str] | None = None
    ) -> dict[str, Any]:
        headers = {}
        if self._api_token:
            headers["Authorization"] = f"Bearer {self._api_token}"
        try:
            async with self._session.get(
                f"{self._base_url}{path}",
                params=params,
                headers=headers,
                timeout=self._timeout,
            ) as response:
                if response.status in (401, 403):
                    raise SimpMusicBridgeAuthenticationError(
                        "SimpMusic bridge rejected the configured API token"
                    )
                if response.status == 404:
                    raise SimpMusicBridgeNotFoundError(
                        f"Bridge resource not found: {path}"
                    )
                if response.status >= 400:
                    detail = (await response.text()).strip()
                    raise SimpMusicBridgeError(
                        f"Bridge returned HTTP {response.status}: {detail[:300]}"
                    )
                payload = await response.json()
        except SimpMusicBridgeError:
            raise
        except (ClientError, TimeoutError, ValueError) as err:
            raise SimpMusicBridgeError(
                f"Could not call SimpMusic bridge: {err}"
            ) from err
        if not isinstance(payload, dict):
            raise SimpMusicBridgeError("Bridge returned a non-object JSON response")
        return payload

    @classmethod
    def _parse_track(cls, payload: Any) -> BridgeTrack:
        if not isinstance(payload, dict):
            raise SimpMusicBridgeError("Bridge returned an invalid track object")
        artists_payload = payload.get("artists")
        if not isinstance(artists_payload, list):
            raise SimpMusicBridgeError("Bridge track is missing an artists list")
        artists = tuple(
            BridgeArtist(
                id=cls._required_string(artist, "id"),
                name=cls._required_string(artist, "name"),
            )
            for artist in artists_payload
            if isinstance(artist, dict)
        )
        if not artists:
            raise SimpMusicBridgeError("Bridge track contains no valid artists")
        return BridgeTrack(
            id=cls._required_string(payload, "id"),
            title=cls._required_string(payload, "title"),
            artists=artists,
            album=cls._optional_string(payload, "album"),
            album_id=cls._optional_string(payload, "album_id"),
            duration_seconds=cls._optional_int(payload, "duration_seconds"),
            thumbnail_url=cls._optional_string(payload, "thumbnail_url"),
            explicit=payload.get("explicit") is True,
        )

    @staticmethod
    def _required_string(payload: dict[str, Any], key: str) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise SimpMusicBridgeError(f"Bridge response has no valid {key}")
        return value.strip()

    @staticmethod
    def _optional_string(payload: dict[str, Any], key: str) -> str | None:
        value = payload.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else None

    @staticmethod
    def _optional_int(payload: dict[str, Any], key: str) -> int | None:
        value = payload.get(key)
        if value is None or isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            raise SimpMusicBridgeError(
                f"Bridge response has an invalid {key}"
            ) from None

    @staticmethod
    def _parse_expiration(value: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool):
            raise SimpMusicBridgeError("Bridge response has an invalid expires_at")
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                try:
                    return int(
                        datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
                    )
                except ValueError:
                    pass
        raise SimpMusicBridgeError("Bridge response has an invalid expires_at")
