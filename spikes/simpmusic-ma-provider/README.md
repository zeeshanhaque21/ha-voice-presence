# SimpMusic Music Assistant provider spike

This spike proves a narrow path from a Music Assistant search request to SimpMusic core and then to a short-lived audio URL.

It intentionally does not embed the SimpMusic Android or desktop application inside Music Assistant.

## Result

The upstream `maxrave-dev/core` scraper has a working JVM target.

Its `YouTube.search` method returns parsed `SongItem` records, and its `YouTube.player` method resolves playable formats.

The provider therefore uses a local HTTP bridge instead of translating Kotlin internals into Python.

```text
Home Assistant voice intent
        -> Music Assistant search and queue
        -> SimpMusic provider
        -> local SimpMusic bridge
        -> GPL SimpMusic core
        -> YouTube Music search and expiring audio URL
```

## Contents

- `provider/simpmusic` is a drop-in experimental Music Assistant provider with a NAS-backed read-through cache.
- `bridge` is a JVM service module that must be built inside a SimpMusic checkout.
- `deploy` contains a pinned container build and a hardened Compose example for running the bridge on the NAS.
- `tests` validate the HTTP boundary without contacting YouTube.

The provider supports track search, track lookup, and HTTP stream resolution.

The bridge filters search results through SimpMusic's extractor and returns only tracks that resolved a playable format at search time.

It caches those short-lived stream details until sixty seconds before expiry, so the usual search-to-play path does not resolve the same track twice.

Library synchronization, playlists, recommendations, account login, and queue mutation are deliberately outside this implementation.
YouTube playback is anonymous in the first release.
Cookie authentication is rejected until the pinned SimpMusic core redacts authenticated headers from every log path.

## Build the bridge

Clone `maxrave-dev/SimpMusic` and initialize its `core` submodule at the commit pinned by that checkout.

Copy or link this spike's `bridge` directory to `<SimpMusic checkout>/simpmusicBridge`.

Add the following lines to the SimpMusic checkout's `settings.gradle.kts`:

```kotlin
include(":simpmusicBridge")
project(":simpmusicBridge").projectDir = file("simpmusicBridge")
```

Build and run it with:

```sh
SIMPMUSIC_BRIDGE_DIR=/absolute/path/to/simpmusicBridge \
  ./gradlew --init-script "$SIMPMUSIC_BRIDGE_DIR/include-bridge.init.gradle" \
  :simpmusicBridge:test :simpmusicBridge:installDist
SIMPMUSIC_CORE_COMMIT="$(git -C core rev-parse HEAD)" \
  ./simpmusicBridge/build/install/simpmusicBridge/bin/simpmusicBridge
```

Set `SIMPMUSIC_BRIDGE_TOKEN` to require bearer authentication.
Prefer `SIMPMUSIC_BRIDGE_TOKEN_FILE` to load that token from a private file or container secret.
Do not set both token options.

Set `SIMPMUSIC_BRIDGE_PORT` to change the default port from `8098`.

The service binds to `127.0.0.1` by default.

Set `SIMPMUSIC_BRIDGE_HOST=0.0.0.0` only when Music Assistant runs in another container or host, and configure a bearer token before exposing that listener.

Because this bridge links directly to GPL-3.0-only SimpMusic core, distribute the bridge under GPL-3.0-only and include the corresponding source and license text.

The Python provider communicates over HTTP and is intentionally kept in a separate process and directory.

## Install the provider

Copy `provider/simpmusic` into `music_assistant/providers/simpmusic` in a Music Assistant server checkout or image.

Restart Music Assistant and add the experimental `SimpMusic Bridge` music provider.

Use `http://<bridge-host>:8098` as the bridge URL and supply the bearer token if one was configured.

Enable the provider cache and set its root to the HAOS NAS media mount, normally `/media/simpmusic-cache`.
Leave download concurrency at one for the first deployment.
At startup, the provider creates its working directories and proves that the mounted root supports a flushed write, atomic rename, and delete.
It logs the cache path plus the filesystem's total and free capacity after the probe succeeds.
The first request streams remotely while a background job validates and atomically publishes a local copy.
Later requests return a Music Assistant `LOCAL_FILE` stream from the completed cache.

The bridge URL must be reachable from the Music Assistant container, so `127.0.0.1` is only correct when both processes share a network namespace.

See [`deploy/README.md`](deploy/README.md) for the pinned NAS container and HAOS media-mount procedure.

## Configure the ESPHome playback target

After the custom Music Assistant add-on is active and the Home Assistant integration is loaded, run:

```sh
task simpmusic:player:configure
```

The task reads `HASS_TOKEN` from Bitwarden Secrets Manager unless it is already present in the environment.
The token must belong to a Home Assistant owner and administrator.
The command uses Home Assistant's authenticated add-on ingress identity, so it does not require browser automation or a separate Music Assistant token.

The task idempotently creates or updates Music Assistant's `hass_players` provider with `media_player.s3_voice_presence_speaker`.
It then finds the Music Assistant wrapper entity by unique ID and assigns its device to the ESPHome player's existing Home Assistant area.
This area alignment lets the built-in media search-and-play intent resolve the Music Assistant wrapper from the voice satellite.
The task also sets Home Assistant's internal URL to the LAN endpoint in `HASS_URL` and verifies that it persisted.
This prevents TTS proxy URLs from using a HAOS VM-private address that the ESP32 cannot route to.

## Validate

Run the provider contract tests from this directory:

```sh
python3 -m unittest discover -s tests -v
```

Check the bridge before installing the provider:

```sh
curl http://127.0.0.1:8098/v1/health
curl --get http://127.0.0.1:8098/v1/search \
  --data-urlencode 'query=Wheels on the Bus' \
  --data-urlencode 'limit=3'
```

Resolve the selected result only at playback time because YouTube stream URLs expire:

```sh
curl http://127.0.0.1:8098/v1/tracks/VIDEO_ID/stream
```

## Bounded live probe

One live probe on 2026-08-26 used SimpMusic core commit `7fa181254ac7ba80d4aa17a5552d1024808c5097`.

A search for `Wheels on the Bus` tested the first nine song candidates and returned two whose streams resolved successfully.

The first returned track was `BEO86-RwjZk`, `The Wheels On The Bus` by Super Simple Songs and Noodle & Pals.

Its selected format was Opus in WebM, and a 1,024-byte range request against the resolved source returned HTTP 206.

That single search took about 7.6 seconds, which is an unverified one-run observation rather than a latency estimate.

The probe proves the boundary can produce playable ranged audio, but it does not establish availability or success rates.

## Production decision gates

Do not promote the spike until repeated tests show that search returns the intended recording, the resolved URL accepts byte ranges, and playback survives URL refresh after expiry.

Pin both the SimpMusic app revision and its `core` submodule revision.

Add structured latency and failure metrics at the provider-to-bridge boundary.

Confirm GPL distribution obligations for the exact packaging model.

Treat upstream extractor breakage as expected operational work because both SimpMusic and Music Assistant describe their YouTube Music integrations as unofficial.
