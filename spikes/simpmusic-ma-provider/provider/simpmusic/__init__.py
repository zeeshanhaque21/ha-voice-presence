"""SimpMusic-backed Music Assistant provider spike."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from music_assistant.constants import CONF_ENTRY_UNOFFICIAL_PROVIDER
from music_assistant.models.music_provider import MusicProvider
from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import (
    ConfigEntryType,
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
    Album,
    Artist,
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
    BridgeStream,
    BridgeTrack,
    SimpMusicBridgeAuthenticationError,
    SimpMusicBridgeClient,
    SimpMusicBridgeError,
    SimpMusicBridgeNotFoundError,
)
from .cache import (
    CacheManager,
    CacheTrackMetadata,
    CacheUnavailableError,
    validate_cache_root,
)
from .constants import (
    CONF_API_TOKEN,
    CONF_BRIDGE_URL,
    CONF_CACHE_ENABLED,
    CONF_CACHE_ROOT,
    CONF_DOWNLOAD_CONCURRENCY,
    CONF_MINIMUM_FREE_SPACE_MB,
    CONF_REMOTE_FALLBACK,
    DEFAULT_BRIDGE_URL,
    DEFAULT_CACHE_ENABLED,
    DEFAULT_CACHE_ROOT,
    DEFAULT_DOWNLOAD_CONCURRENCY,
    DEFAULT_MINIMUM_FREE_SPACE_MB,
    DEFAULT_REMOTE_FALLBACK,
)

if TYPE_CHECKING:
    from music_assistant import MusicAssistant
    from music_assistant.models import ProviderInstanceType
    from music_assistant_models.config_entries import ConfigValueType, ProviderConfig
    from music_assistant_models.provider import ProviderManifest


SUPPORTED_FEATURES = {ProviderFeature.SEARCH}


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize the provider instance."""
    return SimpMusicProvider(mass, manifest, config, SUPPORTED_FEATURES)


async def get_config_entries(
    mass: MusicAssistant,
    instance_id: str | None = None,
    action: str | None = None,
    values: dict[str, ConfigValueType] | None = None,
) -> tuple[ConfigEntry, ...]:
    """Return the Music Assistant module-level provider configuration contract."""
    del mass, instance_id, action, values
    return _provider_config_entries()


def _provider_config_entries() -> tuple[ConfigEntry, ...]:
    """Build the connection and cache settings shared by setup and editing."""
    return (
        CONF_ENTRY_UNOFFICIAL_PROVIDER,
        ConfigEntry(
            key=CONF_BRIDGE_URL,
            type=ConfigEntryType.STRING,
            label="SimpMusic bridge URL",
            required=True,
            default_value=DEFAULT_BRIDGE_URL,
        ),
        ConfigEntry(
            key=CONF_API_TOKEN,
            type=ConfigEntryType.SECURE_STRING,
            label="Bridge bearer token",
            required=False,
        ),
        ConfigEntry(
            key=CONF_CACHE_ENABLED,
            type=ConfigEntryType.BOOLEAN,
            label="Enable NAS cache",
            default_value=DEFAULT_CACHE_ENABLED,
        ),
        ConfigEntry(
            key=CONF_CACHE_ROOT,
            type=ConfigEntryType.STRING,
            label="Cache root",
            default_value=DEFAULT_CACHE_ROOT,
        ),
        ConfigEntry(
            key=CONF_DOWNLOAD_CONCURRENCY,
            type=ConfigEntryType.INTEGER,
            label="Download concurrency",
            default_value=DEFAULT_DOWNLOAD_CONCURRENCY,
            range=(1, 8),
        ),
        ConfigEntry(
            key=CONF_MINIMUM_FREE_SPACE_MB,
            type=ConfigEntryType.INTEGER,
            label="Minimum free space in MiB",
            default_value=DEFAULT_MINIMUM_FREE_SPACE_MB,
            range=(0, 1_048_576),
        ),
        ConfigEntry(
            key=CONF_REMOTE_FALLBACK,
            type=ConfigEntryType.BOOLEAN,
            label="Use remote playback when caching fails",
            default_value=DEFAULT_REMOTE_FALLBACK,
        ),
    )


class SimpMusicProvider(MusicProvider):
    """Expose SimpMusic search and playback to Music Assistant."""

    _client: SimpMusicBridgeClient
    _cache: CacheManager | None = None
    _cache_enabled = False
    _remote_fallback = True

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return post-setup provider options."""
        return _provider_config_entries()

    async def handle_async_init(self) -> None:
        """Create the bridge client and fail early on a bad endpoint or token."""
        bridge_url = str(self.config.get_value(CONF_BRIDGE_URL) or DEFAULT_BRIDGE_URL)
        api_token_value = self.config.get_value(CONF_API_TOKEN)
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
        self._known_tracks: dict[str, BridgeTrack] = {}
        self._cache_enabled = _as_bool(
            self.config.get_value(CONF_CACHE_ENABLED), DEFAULT_CACHE_ENABLED
        )
        self._remote_fallback = _as_bool(
            self.config.get_value(CONF_REMOTE_FALLBACK), DEFAULT_REMOTE_FALLBACK
        )
        if not self._cache_enabled:
            self._cache = None
            return
        cache_root_value = str(
            self.config.get_value(CONF_CACHE_ROOT) or DEFAULT_CACHE_ROOT
        )
        try:
            cache_root = validate_cache_root(cache_root_value)
            concurrency = int(
                self.config.get_value(CONF_DOWNLOAD_CONCURRENCY)
                or DEFAULT_DOWNLOAD_CONCURRENCY
            )
            minimum_free_mb = int(
                self.config.get_value(CONF_MINIMUM_FREE_SPACE_MB)
                if self.config.get_value(CONF_MINIMUM_FREE_SPACE_MB) is not None
                else DEFAULT_MINIMUM_FREE_SPACE_MB
            )
            self._cache = CacheManager(
                cache_root,
                session=self.mass.http_session,
                download_concurrency=concurrency,
                minimum_free_bytes=minimum_free_mb * 1024 * 1024,
            )
            total_bytes, free_bytes = await self._cache.start()
            self.logger.info(
                "SimpMusic cache ready at %s: %.1f MiB free of %.1f MiB",
                cache_root,
                free_bytes / (1024 * 1024),
                total_bytes / (1024 * 1024),
            )
        except (ValueError, CacheUnavailableError) as err:
            if isinstance(err, ValueError) or not self._remote_fallback:
                raise SetupFailedError(f"SimpMusic cache setup failed: {err}") from err
            self.logger.warning("SimpMusic cache is unavailable: %s", err)

    async def search(
        self, search_query: str, media_types: list[MediaType], limit: int = 5
    ) -> SearchResults:
        """Search tracks through the SimpMusic bridge."""
        results = SearchResults()
        if MediaType.TRACK not in media_types:
            return results
        local_tracks = self._cache.search(search_query, limit) if self._cache else []
        try:
            tracks = await self._client.search(search_query, limit=limit)
        except SimpMusicBridgeError as err:
            if not local_tracks:
                raise UnplayableMediaError(f"SimpMusic search failed: {err}") from err
            self.logger.warning(
                "SimpMusic bridge search failed, returning local cache matches: %s", err
            )
            tracks = []
        known_tracks = getattr(self, "_known_tracks", None)
        if known_tracks is None:
            known_tracks = self._known_tracks = {}
        known_tracks.update((track.id, track) for track in tracks)
        # Preserve the source's relevance ranking when it is available.
        # A cached exact-title collision must not displace the bridge's top result.
        merged = list(tracks)
        seen = {track.id for track in merged}
        merged.extend(
            entry.to_bridge_track()
            for entry in local_tracks
            if entry.video_id not in seen
        )
        results.tracks = [self._parse_track(track) for track in merged[:limit]]
        return results

    async def get_track(self, prov_track_id: str) -> Track:
        """Fetch complete track metadata by YouTube video ID."""
        if self._cache and (entry := self._cache.get(prov_track_id)) is not None:
            return self._parse_track(entry.to_bridge_track())
        try:
            track = await self._client.get_track(prov_track_id)
        except SimpMusicBridgeNotFoundError as err:
            raise MediaNotFoundError(f"Track {prov_track_id} was not found") from err
        except SimpMusicBridgeError as err:
            raise MediaNotFoundError(
                f"Could not load track {prov_track_id}: {err}"
            ) from err
        known_tracks = getattr(self, "_known_tracks", None)
        if known_tracks is None:
            known_tracks = self._known_tracks = {}
        known_tracks[track.id] = track
        return self._parse_track(track)

    async def get_album(self, prov_album_id: str) -> Album:
        """Build album metadata from a previously resolved track."""
        source = next(
            (
                track
                for track in getattr(self, "_known_tracks", {}).values()
                if track.album_id == prov_album_id and track.album
            ),
            None,
        )
        if source is None or source.album is None:
            raise MediaNotFoundError(f"Album {prov_album_id} was not found")
        album = Album(
            item_id=prov_album_id,
            provider=self.instance_id,
            name=source.album,
            provider_mappings={
                ProviderMapping(
                    item_id=prov_album_id,
                    provider_domain=self.domain,
                    provider_instance=self.instance_id,
                    available=True,
                    url=f"https://music.youtube.com/browse/{prov_album_id}",
                )
            },
        )
        album.artists = UniqueList(
            ItemMapping(
                media_type=MediaType.ARTIST,
                item_id=artist.id,
                provider=self.instance_id,
                name=artist.name,
            )
            for artist in source.artists
        )
        if source.thumbnail_url:
            album.metadata.images = UniqueList(
                [
                    MediaItemImage(
                        type=ImageType.THUMB,
                        path=source.thumbnail_url,
                        provider=self.instance_id,
                        remotely_accessible=True,
                    )
                ]
            )
        return album

    async def get_artist(self, prov_artist_id: str) -> Artist:
        """Build artist metadata from a previously resolved track."""
        source = next(
            (
                artist
                for track in getattr(self, "_known_tracks", {}).values()
                for artist in track.artists
                if artist.id == prov_artist_id
            ),
            None,
        )
        if source is None:
            raise MediaNotFoundError(f"Artist {prov_artist_id} was not found")
        return Artist(
            item_id=source.id,
            provider=self.instance_id,
            name=source.name,
            provider_mappings={
                ProviderMapping(
                    item_id=source.id,
                    provider_domain=self.domain,
                    provider_instance=self.instance_id,
                    available=True,
                    url=f"https://music.youtube.com/channel/{source.id}",
                )
            },
        )

    async def get_stream_details(
        self, item_id: str, media_type: MediaType
    ) -> StreamDetails:
        """Resolve a fresh stream URL through SimpMusic core just before playback."""
        if media_type != MediaType.TRACK:
            raise MediaNotFoundError(f"Unsupported media type: {media_type}")
        if self._cache and (entry := self._cache.get(item_id)) is not None:
            return StreamDetails(
                provider=self.instance_id,
                item_id=item_id,
                audio_format=AudioFormat(content_type=ContentType.OPUS),
                stream_type=StreamType.LOCAL_FILE,
                path=str(self._cache.absolute_path(entry)),
                can_seek=True,
                allow_seek=True,
            )

        cache_ready = False
        already_active = False
        if self._cache:
            already_active = item_id in self._cache.active_downloads
            readiness_error = self._cache.readiness_error()
            if readiness_error:
                self.logger.warning(
                    "SimpMusic cache write skipped: %s", readiness_error
                )
                if not self._remote_fallback:
                    raise UnplayableMediaError(readiness_error)
            else:
                cache_ready = True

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
        details = self._remote_stream_details(item_id, stream, expiration)
        if (
            self._cache
            and cache_ready
            and not already_active
            and self._cache.mark_scheduled(item_id)
        ):
            coroutine = self._cache_download(item_id, stream)
            try:
                self.mass.create_task(coroutine)
            except Exception:
                coroutine.close()
                self._cache.cancel_scheduled(item_id)
                raise
        return details

    def _remote_stream_details(
        self, item_id: str, stream: BridgeStream, expiration: int | None
    ) -> StreamDetails:
        """Build the immediate HTTP playback response."""
        return StreamDetails(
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

    async def _metadata_for_cache(self, item_id: str) -> CacheTrackMetadata | None:
        known_tracks = getattr(self, "_known_tracks", {})
        track = known_tracks.get(item_id)
        if track is None:
            try:
                track = await self._client.get_track(item_id)
            except SimpMusicBridgeError as err:
                self.logger.warning(
                    "SimpMusic cache skipped because metadata lookup failed: %s", err
                )
                return None
            known_tracks[item_id] = track
            self._known_tracks = known_tracks
        return CacheTrackMetadata.from_bridge_track(track)

    async def _cache_download(self, item_id: str, stream: BridgeStream) -> None:
        if self._cache is None:
            return
        try:
            metadata = await self._metadata_for_cache(item_id)
            if metadata is None:
                self._cache.cancel_scheduled(item_id)
                return
            await self._cache.download_and_publish(metadata, stream, reserved=True)
        except Exception as err:  # noqa: BLE001 - boundary for detached MA task
            self._cache.cancel_scheduled(item_id)
            self.logger.warning(
                "SimpMusic cache download failed for %s: %s", item_id, err
            )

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


def _as_bool(value: object, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.casefold() in {"1", "true", "yes", "on"}
    return bool(value)
