"""SimpMusic-backed Music Assistant provider spike."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from music_assistant.constants import CONF_ENTRY_UNOFFICIAL_PROVIDER
from music_assistant.models.music_provider import MusicProvider
from music_assistant_models.enums import (
    ContentType,
    ImageType,
    MediaType,
    ProviderFeature,
    StreamType,
)
from music_assistant_models.errors import (
    MediaNotFoundError,
    SetupFailedError,
    UnplayableMediaError,
)
from music_assistant_models.media_items import (
    AudioFormat,
    ItemMapping,
    MediaItemImage,
    ProviderMapping,
    SearchResults,
    Track,
    UniqueList,
)
from music_assistant_models.streamdetails import StreamDetails

from .bridge_client import (
    BridgeTrack,
    SimpMusicBridgeAuthenticationError,
    SimpMusicBridgeClient,
    SimpMusicBridgeError,
    SimpMusicBridgeNotFoundError,
)
from .constants import CONF_API_TOKEN, CONF_BRIDGE_URL, DEFAULT_BRIDGE_URL

if TYPE_CHECKING:
    from music_assistant import MusicAssistant
    from music_assistant.models import ProviderInstanceType
    from music_assistant_models.config_entries import ConfigEntry, ProviderConfig
    from music_assistant_models.provider import ProviderManifest


SUPPORTED_FEATURES = {ProviderFeature.SEARCH}


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize the provider instance."""
    return SimpMusicProvider(mass, manifest, config, SUPPORTED_FEATURES)


class SimpMusicProvider(MusicProvider):
    """Expose SimpMusic search and playback to Music Assistant."""

    _client: SimpMusicBridgeClient

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return post-setup provider options."""
        return (CONF_ENTRY_UNOFFICIAL_PROVIDER,)

    async def handle_async_init(self) -> None:
        """Create the bridge client and fail early on a bad endpoint or token."""
        bridge_url = str(self.get_setup_value(CONF_BRIDGE_URL) or DEFAULT_BRIDGE_URL)
        api_token_value = self.get_setup_value(CONF_API_TOKEN)
        api_token = str(api_token_value) if api_token_value else None
        self._client = SimpMusicBridgeClient(
            self.mass.http_session,
            base_url=bridge_url,
            api_token=api_token,
        )
        try:
            health = await self._client.health()
        except SimpMusicBridgeAuthenticationError as err:
            raise SetupFailedError("SimpMusic bridge authentication failed") from err
        except SimpMusicBridgeError as err:
            raise SetupFailedError(f"SimpMusic bridge is unavailable: {err}") from err
        if health.get("service") != "simpmusic-bridge":
            raise SetupFailedError("Configured endpoint is not a SimpMusic bridge")
        self.logger.info(
            "Connected to SimpMusic bridge using core revision %s",
            health.get("simpmusic_core_commit", "unknown"),
        )

    async def search(
        self, search_query: str, media_types: list[MediaType], limit: int = 5
    ) -> SearchResults:
        """Search tracks through the SimpMusic bridge."""
        results = SearchResults()
        if MediaType.TRACK not in media_types:
            return results
        try:
            tracks = await self._client.search(search_query, limit=limit)
        except SimpMusicBridgeError as err:
            raise UnplayableMediaError(f"SimpMusic search failed: {err}") from err
        results.tracks = [self._parse_track(track) for track in tracks]
        return results

    async def get_track(self, prov_track_id: str) -> Track:
        """Fetch complete track metadata by YouTube video ID."""
        try:
            track = await self._client.get_track(prov_track_id)
        except SimpMusicBridgeNotFoundError as err:
            raise MediaNotFoundError(f"Track {prov_track_id} was not found") from err
        except SimpMusicBridgeError as err:
            raise MediaNotFoundError(
                f"Could not load track {prov_track_id}: {err}"
            ) from err
        return self._parse_track(track)

    async def get_stream_details(
        self, item_id: str, media_type: MediaType
    ) -> StreamDetails:
        """Resolve a fresh stream URL through SimpMusic core just before playback."""
        if media_type != MediaType.TRACK:
            raise MediaNotFoundError(f"Unsupported media type: {media_type}")
        try:
            stream = await self._client.get_stream(item_id)
        except SimpMusicBridgeNotFoundError as err:
            raise MediaNotFoundError(f"Track {item_id} was not found") from err
        except SimpMusicBridgeError as err:
            raise UnplayableMediaError(
                f"SimpMusic stream resolution failed: {err}"
            ) from err

        expiration = None
        if stream.expires_at is not None:
            expiration = max(1, stream.expires_at - int(time.time()))
        details = StreamDetails(
            provider=self.instance_id,
            item_id=item_id,
            audio_format=AudioFormat(
                content_type=_content_type_from_mime(stream.mime_type),
                sample_rate=stream.sample_rate or 0,
                channels=stream.channels or 2,
                bit_rate=stream.bitrate or 0,
            ),
            stream_type=StreamType.HTTP,
            path=stream.url,
            can_seek=True,
            allow_seek=True,
            expiration=expiration,
        )
        return details

    def _parse_track(self, source: BridgeTrack) -> Track:
        track = Track(
            item_id=source.id,
            provider=self.instance_id,
            name=source.title,
            provider_mappings={
                ProviderMapping(
                    item_id=source.id,
                    provider_domain=self.domain,
                    provider_instance=self.instance_id,
                    available=True,
                    url=f"https://music.youtube.com/watch?v={source.id}",
                    audio_format=AudioFormat(content_type=ContentType.UNKNOWN),
                )
            },
            duration=source.duration_seconds or 0,
        )
        track.artists = UniqueList(
            ItemMapping(
                media_type=MediaType.ARTIST,
                item_id=artist.id,
                provider=self.instance_id,
                name=artist.name,
            )
            for artist in source.artists
        )
        if source.album and source.album_id:
            track.album = ItemMapping(
                media_type=MediaType.ALBUM,
                item_id=source.album_id,
                provider=self.instance_id,
                name=source.album,
            )
        if source.thumbnail_url:
            track.metadata.images = UniqueList(
                [
                    MediaItemImage(
                        type=ImageType.THUMB,
                        path=source.thumbnail_url,
                        provider=self.instance_id,
                        remotely_accessible=True,
                    )
                ]
            )
        track.metadata.explicit = source.explicit
        return track


def _content_type_from_mime(mime_type: str) -> ContentType:
    """Map SimpMusic's MIME and codec string to Music Assistant's codec enum."""
    normalized = mime_type.casefold()
    if "opus" in normalized:
        return ContentType.OPUS
    if "vorbis" in normalized:
        return ContentType.VORBIS
    container = normalized.split(";", maxsplit=1)[0].strip()
    return {
        "audio/aac": ContentType.AAC,
        "audio/flac": ContentType.FLAC,
        "audio/mp4": ContentType.M4A,
        "audio/mpeg": ContentType.MP3,
        "audio/ogg": ContentType.OGG,
        "audio/wav": ContentType.WAV,
        "audio/x-wav": ContentType.WAV,
    }.get(container, ContentType.UNKNOWN)
