// SPDX-License-Identifier: GPL-3.0-only

package org.havoicepresence.simpmusicbridge

import com.maxrave.kotlinytmusicscraper.YouTube
import com.maxrave.kotlinytmusicscraper.models.SongItem
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.serialization.kotlinx.json.json
import io.ktor.server.application.ApplicationCall
import io.ktor.server.application.call
import io.ktor.server.application.install
import io.ktor.server.engine.embeddedServer
import io.ktor.server.netty.Netty
import io.ktor.server.plugins.contentnegotiation.ContentNegotiation
import io.ktor.server.request.header
import io.ktor.server.response.respond
import io.ktor.server.routing.get
import io.ktor.server.routing.route
import io.ktor.server.routing.routing
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.time.Instant
import java.util.concurrent.ConcurrentHashMap

private val youtube = YouTube()
private val youtubeMutex = Mutex()
private val trackCache = ConcurrentHashMap<String, TrackResponse>()
private val streamCache = ConcurrentHashMap<String, StreamResponse>()
private val apiToken = System.getenv("SIMPMUSIC_BRIDGE_TOKEN")?.takeIf { it.isNotBlank() }

fun main() {
    val port = System.getenv("SIMPMUSIC_BRIDGE_PORT")?.toIntOrNull() ?: 8098
    val host = System.getenv("SIMPMUSIC_BRIDGE_HOST")?.takeIf { it.isNotBlank() } ?: "127.0.0.1"
    embeddedServer(Netty, port = port, host = host) {
        install(ContentNegotiation) {
            json(Json { encodeDefaults = true })
        }
        routing {
            route("/v1") {
                get("/health") {
                    if (!call.authorized()) return@get
                    call.respond(
                        HealthResponse(
                            simpmusicCoreCommit =
                                System.getenv("SIMPMUSIC_CORE_COMMIT") ?: "unknown",
                        ),
                    )
                }
                get("/search") {
                    if (!call.authorized()) return@get
                    val query = call.request.queryParameters["query"]?.trim().orEmpty()
                    if (query.isEmpty()) {
                        call.respond(HttpStatusCode.BadRequest, ErrorResponse("query is required"))
                        return@get
                    }
                    val limit =
                        call.request.queryParameters["limit"]
                            ?.toIntOrNull()
                            ?.coerceIn(1, 50)
                            ?: 5
                    runCatching {
                        val candidates =
                            youtubeMutex
                                .withLock {
                                    youtube
                                        .search(query, YouTube.SearchFilter.FILTER_SONG)
                                        .getOrThrow()
                                }.items
                                .filterIsInstance<SongItem>()
                                .take(limit * 3)
                        val tracks = mutableListOf<TrackResponse>()
                        for (song in candidates) {
                            val stream = resolveStream(song.id).getOrNull() ?: continue
                            val track = trackResponse(song)
                            trackCache[track.id] = track
                            streamCache[track.id] = stream
                            tracks.add(track)
                            if (tracks.size == limit) break
                        }
                        tracks
                    }.onSuccess { tracks ->
                        call.respond(SearchResponse(tracks))
                    }.onFailure { error ->
                        call.respond(
                            HttpStatusCode.BadGateway,
                            ErrorResponse(error.message ?: "SimpMusic search failed"),
                        )
                    }
                }
                get("/tracks/{id}") {
                    if (!call.authorized()) return@get
                    val id = call.parameters["id"].orEmpty()
                    trackCache[id]?.let {
                        call.respond(it)
                        return@get
                    }
                    resolveTrack(id).onSuccess {
                        trackCache[id] = it
                        call.respond(it)
                    }.onFailure { error ->
                        call.respond(
                            HttpStatusCode.NotFound,
                            ErrorResponse(error.message ?: "Track not found"),
                        )
                    }
                }
                get("/tracks/{id}/stream") {
                    if (!call.authorized()) return@get
                    val id = call.parameters["id"].orEmpty()
                    streamCache[id]
                        ?.takeIf { it.expiresAt > Instant.now().epochSecond + 60 }
                        ?.let {
                            call.respond(it)
                            return@get
                        }
                    resolveStream(id).onSuccess {
                        streamCache[id] = it
                        call.respond(it)
                    }.onFailure { error ->
                        call.respond(
                            HttpStatusCode.BadGateway,
                            ErrorResponse(error.message ?: "Stream resolution failed"),
                        )
                    }
                }
            }
        }
    }.start(wait = true)
}

private suspend fun ApplicationCall.authorized(): Boolean {
    val expected = apiToken ?: return true
    if (request.header(HttpHeaders.Authorization) == "Bearer $expected") return true
    respond(HttpStatusCode.Unauthorized, ErrorResponse("invalid bearer token"))
    return false
}

private fun trackResponse(song: SongItem): TrackResponse =
    TrackResponse(
        id = song.id,
        title = song.title,
        artists =
            song.artists.map {
                ArtistResponse(id = it.id ?: "artist:${it.name}", name = it.name)
            },
        album = song.album?.name,
        albumId = song.album?.id,
        durationSeconds = song.duration,
        thumbnailUrl = song.thumbnail,
        explicit = song.explicit,
    )

private suspend fun resolveTrack(id: String): Result<TrackResponse> =
    youtubeMutex.withLock { youtube.player(id) }.map { (_, response, _) ->
        val details = response.videoDetails ?: error("Player returned no track metadata")
        TrackResponse(
            id = details.videoId,
            title = details.title ?: details.videoId,
            artists = listOf(ArtistResponse(details.channelId, details.author ?: "Unknown Artist")),
            durationSeconds = details.lengthSeconds.toIntOrNull(),
            thumbnailUrl = details.thumbnail.thumbnails.maxByOrNull { it.width ?: 0 }?.url,
        )
    }

private suspend fun resolveStream(id: String): Result<StreamResponse> =
    youtubeMutex.withLock { youtube.player(id) }.map { (cpn, response, _) ->
        val streamingData = response.streamingData ?: error("Player returned no streaming data")
        val format =
            (streamingData.formats.orEmpty() + streamingData.adaptiveFormats)
                .filter { it.isAudio && !it.url.isNullOrBlank() }
                .maxByOrNull { it.bitrate }
                ?: error("Player returned no playable audio format")
        val baseUrl = requireNotNull(format.url)
        val streamUrl =
            if (cpn.isNullOrBlank()) {
                baseUrl
            } else {
                "$baseUrl${if ('?' in baseUrl) '&' else '?'}cpn=$cpn"
            }
        StreamResponse(
            url = streamUrl,
            mimeType = format.mimeType,
            bitrate = format.bitrate,
            sampleRate = format.audioSampleRate,
            channels = format.audioChannels,
            contentLength = format.contentLength,
            expiresAt = Instant.now().epochSecond + streamingData.expiresInSeconds,
        )
    }

@Serializable
private data class HealthResponse(
    val service: String = "simpmusic-bridge",
    @SerialName("simpmusic_core_commit") val simpmusicCoreCommit: String,
)

@Serializable
private data class SearchResponse(val tracks: List<TrackResponse>)

@Serializable
private data class ArtistResponse(val id: String, val name: String)

@Serializable
private data class TrackResponse(
    val id: String,
    val title: String,
    val artists: List<ArtistResponse>,
    val album: String? = null,
    @SerialName("album_id") val albumId: String? = null,
    @SerialName("duration_seconds") val durationSeconds: Int? = null,
    @SerialName("thumbnail_url") val thumbnailUrl: String? = null,
    val explicit: Boolean = false,
)

@Serializable
private data class StreamResponse(
    val url: String,
    @SerialName("mime_type") val mimeType: String,
    val bitrate: Int? = null,
    @SerialName("sample_rate") val sampleRate: Int? = null,
    val channels: Int? = null,
    @SerialName("content_length") val contentLength: Long? = null,
    @SerialName("expires_at") val expiresAt: Long,
)

@Serializable
private data class ErrorResponse(val error: String)
