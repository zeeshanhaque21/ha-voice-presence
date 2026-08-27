# Plan 001: Add voice-requested music playback

> **Executor instructions**: Follow this plan step by step.
> Run every verification command and confirm the expected result before moving to the next step.
> If anything in the STOP conditions occurs, stop and report it instead of improvising.
> When done, update this plan's status row in `plans/README.md`.
>
> **Drift check (run first)**: `git diff --stat b066f81..HEAD -- voice-presence-s3-4mb.yaml speaker-music-test.yaml home-assistant/README.md README.md spikes/simpmusic-ma-provider`
> **SimpMusic baseline check**: `git show --stat --oneline 3ea3ff6 -- spikes/simpmusic-ma-provider`
> If any in-scope file changed since this plan was written, compare the current-state excerpts below with the live files.
> Stop if the audio graph, voice-assistant callbacks, Home Assistant area assumptions, or SimpMusic provider contract no longer match.

## Status

- **Priority**: P1
- **Effort**: L
- **Risk**: HIGH
- **Depends on**: SimpMusic provider spike commit `3ea3ff6`
- **Category**: direction
- **Planned at**: commit `b066f81`, 2026-08-26
- **Revised for SimpMusic**: 2026-08-26
- **Implementation**: Firmware and provider changes are merged; the NAS mount is provisioned and the local HAOS add-on is being packaged on `feat/simpmusic-haos-app`
- **OTA scope added**: The user explicitly requested OTA support on 2026-08-26 after the original plan excluded partition changes

## Repository implementation evidence

The 2026-08-26 repository implementation validates and compiles with ESPHome 2026.8.0.
The OTA-enabled speaker-only image is 936,435 bytes and uses 109,335 bytes of compile-time DIRAM.
It leaves 52 percent of each `0x1E0000` application slot free.
The OTA-enabled production image is 1,278,023 bytes and uses 116,143 bytes of compile-time DIRAM.
It leaves 35 percent of each `0x1E0000` application slot free.
These are flash and static RAM build metrics, not runtime PSRAM or playback-stability evidence.

The structural configuration suite passes three tests covering both audio graphs, voice ducking restoration, and amplifier ownership.
The SimpMusic provider passes Ruff and all 22 contract tests, including the NAS startup write probe and capacity result.
Flashing, ten-minute playback, HAOS network-storage verification, Music Assistant entity routing, cold and warm live requests, and restart recovery remain deployment gates.

## Outcome and decision

The device will accept a request such as `Hey Jarvis, play Wheels on the Bus`, resolve the requested title through Home Assistant and Music Assistant, and play the result through its existing MAX98357A and 3 W mono speaker.
The selected backend is the experimental SimpMusic Music Assistant provider in `spikes/simpmusic-ma-provider`.
The provider calls a local JVM bridge backed by SimpMusic core, plays an uncached result immediately from its resolved source, and saves a validated local copy to NAS-backed HAOS media storage in the background.
Later searches prefer completed cached tracks, and playback returns a Music Assistant `LOCAL_FILE` stream without calling SimpMusic or YouTube.
YouTube playback is anonymous in the first release.
Authenticated cookie mode remains disabled until the pinned SimpMusic core proves that it redacts cookies and authorization headers from every log path.
Music Assistant remains responsible for search orchestration, queueing, and player control.
The device uses separate ESPHome media and announcement pipelines feeding one mixer.
The implementation starts with the existing speaker-only firmware as a controlled spike because the production board has only 2 MB PSRAM and also runs two microphones, Micro Wake Word, radar, and environmental sensors.

![SimpMusic NAS cache pipeline](001-simpmusic-nas-cache.png)

The editable source is [`001-simpmusic-nas-cache.drawio`](001-simpmusic-nas-cache.drawio).

Four designs were considered:

| Design | Effort | Strength | Limitation | Verdict |
|---|---:|---|---|---|
| Fixed local file plus a Home Assistant sentence trigger | S | Deterministic and can use the existing announcement pipeline | One automation per title or alias, no general catalog or queue | Use as an end-to-end proof only |
| Music Assistant plus SimpMusic bridge, NAS cache, and a dual-pipeline ESPHome player | L | General title search, durable local reuse, queues, pause and resume, normal media state | Uses unofficial YouTube Music endpoints and requires downloader, storage, and cache-consistency logic | Selected for this implementation |
| Music Assistant plus another supported catalog provider | M | Smaller custom maintenance surface and potentially stronger service stability | May require a paid account or lack the requested catalog | Retain as the fallback |
| Standalone query-to-stream service outside Music Assistant | L | Complete control over ranking and provider rules | Reimplements queues, player control, retries, and metadata | Reject |

## Why this matters

The hardware audio path already works and the wake phrase already starts Assist, but the production firmware exposes only an announcement pipeline.
ESPHome requires media and announcement pipelines to use distinct logical speakers, so normal music playback needs mixer inputs even though both inputs ultimately feed the same physical I2S speaker.
Home Assistant already includes the `HassMediaSearchAndPlay` intent, while Music Assistant can search configured libraries and providers and import Home Assistant media players.
The SimpMusic provider supplies Music Assistant with track search, track metadata, and a short-lived playable URL without moving queue state into the bridge.
The provider-owned read-through cache uses the stable source video ID as its key, so title collisions and renamed files do not determine identity.
Keeping cache lookup inside the SimpMusic provider avoids waiting for a Music Assistant filesystem rescan before the next request can use the saved file.
The NAS is the durable storage boundary, while the HAOS VM and Music Assistant database remain reconstructable consumers of tagged audio files and sidecar metadata.
This design keeps provider behavior and music selection off the ESP32 and leaves the device responsible only for streaming and playback.

## Baseline state before this implementation

Relevant files:

- `voice-presence-s3-4mb.yaml` is the production ESPHome configuration flashed to the ESP32-S3 SuperMini.
- `speaker-music-test.yaml` is the isolated MAX98357A test configuration and deliberately excludes microphones, wake word, radar, I2C, buttons, and LEDs.
- `home-assistant/README.md` records that the device is assigned to the `Living Room` area and explains deployment of custom Assist sentences.
- `partitions_4mb_no_ota.csv` gives the firmware one `0x3F0000` byte factory partition and no OTA slot.
- `partitions_4mb_ota.csv` provides two `0x1E0000` application slots and becomes the production layout in this implementation.
- `spikes/simpmusic-ma-provider/provider/simpmusic` is the experimental Music Assistant provider.
- `spikes/simpmusic-ma-provider/bridge` is the JVM bridge that links to SimpMusic core.
- `spikes/simpmusic-ma-provider/haos-addon` is the local HAOS add-on template pinned to Music Assistant 2.9.13.
- `spikes/simpmusic-ma-provider/assemble_haos_addon.py` combines that template with the canonical provider source without duplicating it in the repository.
- `spikes/simpmusic-ma-provider/tests` validates the provider-to-bridge boundary and HAOS package assembly without contacting YouTube.
- `spikes/simpmusic-ma-provider/README.md` contains build, installation, licensing, and bounded live-probe evidence.
- `plans/001-simpmusic-nas-cache.drawio` documents the cold-request and warm-request data paths.

Before this branch, the production I2S speaker and announcement-only media player looked like this:

```yaml
# voice-presence-s3-4mb.yaml:259-282
speaker:
  - platform: i2s_audio
    id: va_spk
    i2s_audio_id: i2s_spk
    dac_type: external
    i2s_dout_pin: ${spk_din}
    channel: mono
    bits_per_sample: 16bit
    buffer_duration: 1000ms
    timeout: never

media_player:
  - platform: speaker
    name: Speaker
    id: ha_speaker
    volume_initial: 100%
    announcement_pipeline:
      speaker: va_spk
      format: NONE
      sample_rate: 16000
      num_channels: 1
```

Before this branch, the voice assistant bypassed the media player and wrote directly to the physical speaker:

```yaml
# voice-presence-s3-4mb.yaml:304-318
voice_assistant:
  id: va
  microphone:
    - microphone: va_mics
      channels: 0
    - microphone: va_mics
      channels: 1
  speaker: va_spk
  micro_wake_word: mww
  noise_suppression_level: 2
  auto_gain: 31dBFS
  volume_multiplier: 2.0
```

Before this branch, amplifier ownership was split between media-player callbacks and voice-assistant callbacks:

```yaml
# voice-presence-s3-4mb.yaml:283-290,328-345
on_play:
  - switch.turn_on: amp_enable
on_announcement:
  - switch.turn_on: amp_enable
on_idle:
  - switch.turn_off: amp_enable
on_pause:
  - switch.turn_off: amp_enable

on_tts_start:
  - switch.turn_on: amp_enable
on_end:
  - switch.turn_off: amp_enable
on_error:
  - switch.turn_off: amp_enable
```

That split is unsafe for music because `voice_assistant.on_end` can shut down the amplifier after the media player has started a song.
The full implementation must make the media-player state machine the sole amplifier owner.

The repository uses short imperative commit subjects such as `Fix living room speaker volume intent` and `Add speaker playback tests and update project assets`.
Match that style.

## Upstream constraints

- ESPHome's speaker media player supports FLAC, MP3, OPUS, and WAV and lets Home Assistant proxy and transcode media to a configured format and sample rate.
- ESPHome requires announcement and media pipelines to output to unique logical speakers and recommends a mixer when they share one physical output.
- ESPHome warns that audio and voice components are RAM and CPU intensive.
- The default media-player buffer is 1,000,000 bytes per pipeline, which is unsuitable as an unmeasured default on a board with 2 MB PSRAM.
- ESPHome reports FLAC as the lowest-CPU decoded format and recommends external PSRAM.
- Home Assistant's built-in `HassMediaSearchAndPlay` intent accepts a required `search_query` plus an optional media class.
- Music Assistant can import Home Assistant players, exposes its own player entities, and supports provider URIs, provider URLs, and text searches through `play_media`.
- SimpMusic does not expose a supported server API, so the selected integration links its Kotlin Multiplatform core into a small JVM HTTP bridge.
- The bridge returns only search candidates whose audio stream resolves at search time and caches the selected short-lived stream until sixty seconds before expiry.
- The bridge binds to `127.0.0.1` by default and must use bearer authentication before listening on a non-loopback interface.
- The bridge links directly to GPL-3.0-only SimpMusic core, so distributed bridge builds must include corresponding source and license text.
- SimpMusic and Music Assistant both describe their YouTube Music integrations as unofficial, so extractor breakage is an expected operational risk.
- One bounded probe on 2026-08-26 resolved `Wheels on the Bus` to ranged Opus/WebM audio, but that single run is not availability or latency evidence.
- HAOS network storage supports NFS and SMB/CIFS targets with `Media` usage, which creates a named directory under `/media` that Home Assistant and apps can access.
- Music Assistant on HAOS can access only `/media` for local-disk sources, so the cache root must be beneath `/media` rather than an arbitrary host path.
- Music Assistant also supports direct NFS and SMB filesystem sources, but the SimpMusic provider must own cache-hit selection to guarantee immediate local reuse without a library rescan.
- Music Assistant does not list WebM as a local track extension, so downloaded WebM/Opus audio must be losslessly remuxed into an Ogg Opus file with an `.opus` extension before publication.
- Music Assistant requires useful embedded tags and expects an album artist for reliable filesystem import and cross-provider linking.

Primary references:

- <https://esphome.io/components/media_player/speaker/>
- <https://esphome.io/components/speaker/mixer/>
- <https://esphome.io/components/speaker/resampler/>
- <https://esphome.io/components/voice_assistant/>
- <https://developers.home-assistant.io/docs/intent_builtin/>
- <https://www.home-assistant.io/integrations/music_assistant/>
- <https://www.home-assistant.io/integrations/media_source/>
- <https://www.home-assistant.io/common-tasks/os/#network-storage>
- <https://www.music-assistant.io/music-providers/filesystem/>
- <https://github.com/maxrave-dev/SimpMusic>
- [SimpMusic provider spike](../spikes/simpmusic-ma-provider/README.md)

## Commands you will need

Run repository commands through `rtk`.
Do not print or commit `secrets.yaml`.

| Purpose | Command | Expected on success |
|---|---|---|
| Validate production YAML | `rtk esphome config voice-presence-s3-4mb.yaml >/dev/null` | Exit 0 |
| Validate spike YAML | `rtk esphome config speaker-music-test.yaml >/dev/null` | Exit 0 |
| Compile production firmware | `rtk esphome compile voice-presence-s3-4mb.yaml` | Exit 0 and application fits the `0x3F0000` partition |
| Compile spike firmware | `rtk esphome compile speaker-music-test.yaml` | Exit 0 and application fits its configured partition |
| Flash production firmware | `rtk esphome run voice-presence-s3-4mb.yaml --device /dev/cu.usbmodem1101` | Upload succeeds and logs reach the running device |
| Read production logs | `rtk esphome logs voice-presence-s3-4mb.yaml --device /dev/cu.usbmodem1101` | Device remains connected without reboot loops |
| Check Home Assistant config | `ha core check` on the Home Assistant host | Reports valid configuration |
| Test SimpMusic provider | `cd spikes/simpmusic-ma-provider && rtk uvx ruff format --check provider tests && rtk uvx ruff check provider tests && rtk uv run --with music-assistant-models==1.1.204 --with aiohttp python -m unittest discover -s tests -v` | Ruff passes and all provider tests pass |
| Test ESPHome audio graph | `rtk uv run --with pyyaml python -m unittest discover -s tests -v` | All structural configuration tests pass |
| Build SimpMusic bridge | `./gradlew :simpmusicBridge:installDist` in the pinned SimpMusic checkout | Gradle reports `BUILD SUCCESSFUL` |
| Check bridge identity | `curl http://127.0.0.1:8098/v1/health` with authorization if configured | JSON identifies `simpmusic-bridge` and the pinned core commit |
| Check bridge search | `curl --get http://127.0.0.1:8098/v1/search --data-urlencode 'query=Wheels on the Bus' --data-urlencode 'limit=3'` with authorization if configured | At least one playable track is returned |
| Check NAS cache mount | `test -d /media/simpmusic-cache && test -w /media/simpmusic-cache && df -h /media/simpmusic-cache` inside the Music Assistant app | Directory exists, is writable, and reports the NAS filesystem capacity |
| Inspect published cache files | `find /media/simpmusic-cache/tracks -maxdepth 4 -type f` inside the Music Assistant app | Only completed audio and sidecar files are visible outside `_partial` |
| Check whitespace | `rtk git diff --check` | Exit 0 with no output |
| Check scope | `rtk git status --short` | Only in-scope files and `plans/README.md` are changed |

## Suggested executor toolkit

- Use codebase-memory for source-code discovery and tracing.
- Use literal search only for YAML keys, entity names, log messages, and documentation text.
- Consult the linked ESPHome and Home Assistant documentation before changing component syntax because the repository requires ESPHome 2026.6 or newer and the installed CLI is 2026.8.0.
- Use `treehouse` for the worktree lease if the work will end in a branch, commit, or pull request.

## Scope

**In scope:**

- `speaker-music-test.yaml`
- `voice-presence-s3-4mb.yaml`
- `home-assistant/README.md`
- `spikes/simpmusic-ma-provider/README.md`
- `spikes/simpmusic-ma-provider/bridge`
- `spikes/simpmusic-ma-provider/deploy`
- `spikes/simpmusic-ma-provider/provider/simpmusic`
- `spikes/simpmusic-ma-provider/tests`
- `tests/test_voice_music_config.py`
- `partitions_4mb_ota.csv`
- `plans/001-simpmusic-nas-cache.drawio`
- `plans/001-simpmusic-nas-cache.png`
- `README.md` only if the user-facing behavior or wiring notes need a concise update
- `plans/README.md` for status only

**Out of scope:**

- `secrets.yaml` and all provider credentials
- `voice-stack/server.py` and the Jetson STT/TTS service
- The enclosure and wiring files
- Bluetooth or A2DP support, which is unavailable on this ESP32-S3 hardware
- Downloading or committing a copyrighted recording
- Provider features beyond the spike's track search, track lookup, and stream resolution contract
- SimpMusic account login, library synchronization, playlists, recommendations, and queue mutation
- Reimplementing SimpMusic core or its extractor in Python
- Persisting partial downloads, expiring source URLs, bearer tokens, or cookies
- Automatic eviction of completed tracks in the first release
- Treating the cache as a substitute for NAS snapshots or backups

## Git workflow

- Lease an isolated worktree through `treehouse` and use branch `feat/voice-music-playback`.
- Commit the isolated speaker spike before changing the production firmware.
- Push each working commit promptly if a remote branch is authorized.
- Use imperative subjects matching the repository, for example `Add dual-pipeline speaker music playback`.
- Do not push or open a pull request unless the operator requested it.

## Steps

### Step 1: Record the production baseline

Validate and compile both current YAML files before editing them.
Record the current firmware byte count from the compile output and capture the first five minutes of production boot logs.
The baseline evidence must include whether there are allocation failures, watchdog resets, I2S underruns, or repeated API disconnects.
Do not infer free-memory headroom from firmware size because flash and RAM are separate constraints.

**Verify**: Run both ESPHome validation commands and both compile commands from the command table.
All four commands must exit 0.

### Step 2: Prove the dual-pipeline graph in the isolated speaker firmware

Modify `speaker-music-test.yaml` before touching the production configuration.
Keep its existing pin assignments and its exclusion of microphones, radar, I2C, wake word, and voice assistant.

Build the audio graph in the shape documented by ESPHome:

1. Keep one physical I2S speaker as the final MAX98357A output and set it to 48,000 Hz, mono, 16-bit audio.
2. Add one mixer speaker that outputs to the physical I2S speaker and exposes distinct announcement and media source speakers.
3. Add one resampler speaker for each mixer input.
4. Point `announcement_pipeline` and the new `media_pipeline` at different resampler speakers.
5. Configure both pipelines as mono FLAC at 48,000 Hz so Home Assistant performs one known transcode and the firmware does not compile every decoder through `format: NONE`.
6. Set `buffer_size: 192000` explicitly so the two pipelines reserve 384,000 bytes rather than the 2,000,000-byte combined default.
7. Start with `task_stack_in_psram: false` because ESPHome recommends enabling it only after observed allocation pressure.
8. Set first-boot volume to 30 percent and retain the existing amplifier on-play, on-announcement, on-idle, and on-pause behavior.

Use a legally obtained local test file placed on Home Assistant under `/media/local/voice-tests/`.
Use a 48 kHz mono FLAC for the controlled test and keep that media file outside this repository.
Play the same file once through the announcement pipeline and once through the media pipeline so the two paths can be compared directly.

Run one playback for at least ten continuous minutes or repeat the same file until ten minutes have elapsed.
Capture logs throughout the run.

**Verify**: `rtk esphome config speaker-music-test.yaml >/dev/null && rtk esphome compile speaker-music-test.yaml` exits 0.
After flashing, both pipeline tests produce audible audio, preserve a stable API connection, and produce no reboot, allocation-failure, watchdog, or repeated-underrun log events during the ten-minute run.

### Step 3: Move the proven graph into the production firmware

Apply the same physical-speaker, mixer, resampler, codec, sample-rate, channel-count, and buffer settings to `voice-presence-s3-4mb.yaml`.
Do not increase the initial buffer merely because the isolated spike had more free memory.

Switch both music-capable firmware configurations to `partitions_4mb_ota.csv` and enable the ESPHome OTA platform.
The first deployment of this layout must use USB, while later updates can use OTA.
Both compiled applications must fit independently inside the `0x1E0000` application slots.

Change the voice assistant from `speaker: va_spk` to `media_player: ha_speaker` so Assist responses use the announcement pipeline.
Do not configure both keys because ESPHome defines them as mutually exclusive.

Make the media player the sole owner of `amp_enable`:

- Keep amplifier-on behavior in `media_player.on_play` and `media_player.on_announcement`.
- Keep amplifier-off behavior in `media_player.on_idle` and `media_player.on_pause`.
- Remove amplifier switching from `voice_assistant.on_tts_start`, `voice_assistant.on_end`, and `voice_assistant.on_error`.
- Preserve the existing status-LED behavior and wake-word restart behavior.

On `voice_assistant.on_start`, use `mixer_speaker.apply_ducking` to reduce the media mixer input by 30 dB over 100 ms.
On both `voice_assistant.on_end` and `voice_assistant.on_error`, restore the media mixer input to 0 dB over 300 ms.
Do not pause or auto-resume the media pipeline inside these callbacks because an explicit voice command such as pause or stop must remain authoritative.
This keeps the queue moving quietly during the short interaction and avoids stale resume-state bugs.

Compile before flashing.
Compare the full-firmware behavior against the isolated spike using the same file, same Home Assistant action, same volume, and same ten-minute duration.
If only the full firmware fails, treat the extra production components or memory pressure as the finding instead of changing the provider layer.

**Verify**: `rtk esphome config voice-presence-s3-4mb.yaml >/dev/null && rtk esphome compile voice-presence-s3-4mb.yaml` exits 0 and fits the factory partition.
After flashing, the device completes a ten-minute stream without rebooting or disconnecting, and a normal Assist response remains audible.

### Step 4: Provision NAS-backed media storage in HAOS

Create a dedicated NAS dataset or share for the cache instead of growing the HAOS virtual disk.
Prefer NFS when the NAS and HAOS VM have stable local-network addressing and export permissions.
Use SMB 3.0 or newer when the NAS access-control model makes SMB easier to operate.
Do not expose either protocol outside the trusted LAN.

In Home Assistant, open Settings, System, Storage and add the NAS target as network storage with usage `Media` and name `simpmusic_cache`.
HAOS should expose the resulting share to Home Assistant apps at `/media/simpmusic_cache`.
Create `/media/simpmusic_cache/tracks` for published audio and `/media/simpmusic_cache/_partial` for incomplete work.
Keep staging and final files on the same mounted filesystem so the final rename can be atomic.

Add a cache-root setup check to the SimpMusic provider.
The check must create a small temporary file, flush it, rename it inside the cache root, delete it, and report the filesystem capacity.
Stop if the Music Assistant app sees the mount as read-only or if the reported capacity belongs to the HAOS VM disk rather than the NAS.

Enable NAS snapshots or backup policy for this dataset independently of Home Assistant backups.
The cache remains reconstructable, but the stated requirement is persistence on the NAS.

**Verify**: The cache-root check succeeds from the Music Assistant process, the path resolves beneath `/media/simpmusic_cache`, and a file written there is visible in the NAS dataset.

### Step 5: Extend the SimpMusic provider with a read-through cache

Keep the JVM bridge responsible only for SimpMusic search and stream resolution.
Put cache selection and download orchestration in the Python Music Assistant provider because that process can return `StreamType.LOCAL_FILE` for a completed NAS file.

Add provider settings for cache enablement, cache root, download concurrency, minimum free space, and remote-play fallback.
Reject cache roots outside `/media` on HAOS.
Default download concurrency to one and do not implement automatic eviction in the first release.

Use the SimpMusic or YouTube video ID as the cache key.
Build an in-memory index from one JSON sidecar per completed track during provider startup.
Each sidecar must include schema version, video ID, relative audio path, title, artists, album, duration, MIME type, byte size, checksum, and completion timestamp.
Never store the expiring source URL, bearer token, cookies, or request headers.

Search the completed-cache index before calling the bridge.
Return normalized title and artist matches first, then merge live SimpMusic results and deduplicate them by video ID.
If the bridge is unavailable, return matching completed cache entries rather than failing the entire search.

Change `get_stream_details` to follow this order:

1. If a completed sidecar and matching audio file exist and pass the recorded size check, return `StreamType.LOCAL_FILE` with the absolute `/media/simpmusic_cache/...` path.
2. If a download for the same video ID is already running, return a fresh remote stream for immediate playback without starting a second job.
3. On a cold miss, resolve a fresh SimpMusic stream, schedule one background cache job through `mass.create_task`, and return the remote HTTP stream immediately.
4. If NAS storage is unavailable or below the minimum free-space threshold, log a cache-specific warning and continue remote playback when fallback is enabled.

The background job must download into `_partial` with a unique `.part` name and stream bytes to disk without buffering the whole track in memory.
Validate the expected byte count when present and inspect the audio with ffprobe before publication.
Losslessly remux WebM/Opus into an Ogg Opus `.opus` file with ffmpeg using stream copy rather than lossy transcoding.
Write `TITLE`, `ARTIST`, `ALBUMARTIST`, and `ALBUM` tags, using `Singles` when no album is available and the track artist as album artist when no separate value exists.
Use a sanitized `Artist/Album/Title [ytm-VIDEO_ID].opus` layout with valid UTF-8 names and no path traversal or emoji on SMB.

Flush the completed audio, atomically rename it from `_partial` into `tracks`, then atomically publish the sidecar last.
A sidecar is the commit marker, so no request may use a file that lacks a completed sidecar.
On failure, retain no published file and retry from a newly resolved URL on a future request.
On startup, delete only stale files inside `_partial` after verifying they are not owned by an active job.

Do not configure the same directory as a separate Music Assistant filesystem source in the first release.
The SimpMusic provider already serves cache hits directly, while a second provider can create duplicate library items before metadata linking is proven.

**Verify**: Unit tests cover cache hit, cold miss, duplicate in-flight request, interrupted download, invalid media, atomic publication, sidecar reconstruction, low disk space, NAS outage, and local search while the bridge is unavailable.

### Step 6: Deploy the SimpMusic bridge and caching provider

Run the provider tests from the command table before deploying either component.
Clone `maxrave-dev/SimpMusic`, initialize its `core` submodule, and record both revisions.
Use the revisions from the successful spike as the initial controlled baseline, including core commit `7fa181254ac7ba80d4aa17a5552d1024808c5097`.
Stop if that core revision is unavailable or no longer builds rather than silently moving to a different extractor revision.

Copy or link `spikes/simpmusic-ma-provider/bridge` into the SimpMusic checkout as `simpmusicBridge`.
Register that module in the checkout's `settings.gradle.kts` exactly as documented in the spike README, then build `:simpmusicBridge:installDist`.
Run the bridge on a host reachable from Music Assistant.
Keep the default `127.0.0.1` listener when both processes share a network namespace.
If container or host separation requires `SIMPMUSIC_BRIDGE_HOST=0.0.0.0`, set a strong `SIMPMUSIC_BRIDGE_TOKEN` and restrict ingress to the Music Assistant host.
Prefer `SIMPMUSIC_BRIDGE_TOKEN_FILE` so the bridge token is mounted as a secret rather than placed in an environment variable.
Use `spikes/simpmusic-ma-provider/deploy/compose.yaml` when running the bridge as a container on the NAS.
Do not configure `SIMPMUSIC_YOUTUBE_COOKIE_FILE` in the first release.
Set `SIMPMUSIC_CORE_COMMIT` so the health endpoint reports the deployed revision.

Call `/v1/health`, then search for `Wheels on the Bus` through `/v1/search`.
Resolve the first returned track through `/v1/tracks/VIDEO_ID/stream` and send a 1,024-byte range request to the returned URL.
Require HTTP 206 and non-empty audio bytes before installing the provider.
Record the returned title, artist, video ID, MIME type, and core revision.
Do not treat the elapsed time or candidate success ratio from one run as a performance or availability measurement.

Run `spikes/simpmusic-ma-provider/assemble_haos_addon.py` to create a self-contained local HAOS add-on directory.
The assembly must copy the canonical provider into the pinned Music Assistant 2.9.13 image and record its source digest.
Install the assembled directory as a local HAOS add-on without removing the official Music Assistant add-on.
Stop the official add-on only for the controlled runtime validation because both servers use the same host ports.
Start the custom add-on and add the experimental `SimpMusic Bridge` music provider.
Configure the reachable bridge URL, bearer token, and `/media/simpmusic_cache` cache root through the provider setup flow.
Never place the bearer token or a resolved private media URL in this repository.

**Verify**: Provider setup reports a healthy bridge and writable NAS cache, and Music Assistant search identifies the result with the `simpmusic` provider domain.

### Step 7: Configure Home Assistant player routing

Add the official Home Assistant Music Assistant integration.

Run `task simpmusic:player:configure` with an owner/admin `HASS_TOKEN` available through Bitwarden Secrets Manager or the environment.
The task uses Home Assistant's authenticated add-on ingress identity and does not require browser automation or a separate Music Assistant token.
It idempotently enables Music Assistant's `hass_players` provider and imports the original ESPHome `Speaker` entity.
Music Assistant will create a second Home Assistant player entity representing the imported player.
The task finds that wrapper by unique ID and assigns its device to the original ESPHome device's `Living Room` area.
Expose the wrapper entity to Assist.
Hide the original ESPHome player from Assist to avoid ambiguous duplicate area targets while leaving it available to Music Assistant.

Use Home Assistant Developer Tools to call `music_assistant.search` with `Wheels on the Bus` before testing voice.
Record the chosen track, SimpMusic provider mapping, and URI because multiple recordings may share that title.
Then call `music_assistant.play_media` or `media_player.play_media` against the Music Assistant player and confirm that audio reaches the ESPHome device.

Do not add a custom sentence for the general case unless the built-in `HassMediaSearchAndPlay` intent fails with the current Home Assistant language pack.
The built-in intent already accepts a free-form search query and can target an area or named player.
If a specific recording must always win, document its provider URI as a separate explicit alias rather than changing general search ranking.

Update `home-assistant/README.md` with the final entity names, area assignment, exposure rule, SimpMusic bridge location, NAS cache mount, provider setup steps, and the deterministic-alias procedure.
Do not include credentials, bearer tokens, resolved stream URLs, or a copyrighted media URL.

**Verify**: `ha core check` on the Home Assistant host succeeds.
The Music Assistant player is the only Assist-exposed music player in `Living Room`, a direct search-and-play action produces audio on the device, and the selected item appears in the Music Assistant queue.

### Step 8: Prove cold playback and warm local reuse

Begin with no completed cache entry for `Wheels on the Bus`.
Say `Hey Jarvis, play Wheels on the Bus` and confirm audible playback starts from the remote SimpMusic stream without waiting for the download to finish.
Confirm exactly one background job writes only beneath `_partial` while the track plays.

Wait for validation, remuxing, tagging, audio rename, and sidecar publication to finish.
Record the final relative path, byte size, checksum, and video ID.
Confirm no `.part` file or expiring URL appears under `tracks`.

Stop the SimpMusic bridge or block its upstream network access without unmounting the NAS.
Repeat the same voice request.
The cached metadata search must find the title locally, and `get_stream_details` must return `LOCAL_FILE` without calling the bridge or YouTube.
Restore the bridge and repeat the same cold-to-warm sequence for a second title to prove the implementation is not hard-coded.

During playback at 30 percent volume, try `Hey Jarvis, pause the music`, `resume the music`, and `stop the music` five times each.
Trigger an Assist response while music is active and verify that normal media ducks, the response is audible, and normal media returns to its prior level after the interaction.
Reboot the ESP32 and Home Assistant once, leave the bridge stopped, and repeat one cached request to prove storage, cache-index reconstruction, entity discovery, and local routing survive restart.

Wake-word recognition during loud self-playback is a separate measured result because this hardware has no acoustic echo cancellation.
If wake recognition while music is playing is unreliable, document the measured sample size and keep the front button as the interruption fallback instead of claiming an AEC fix.

**Verify**: Two titles each pass one cold request and five warm requests, every warm request succeeds with the bridge unavailable, and no warm request opens an upstream media connection.

### Step 9: Verify failure, recovery, and storage invariants

Skip a cold track before its background download completes.
The cache job may continue, but only a fully validated file and sidecar may become visible under `tracks`.
Terminate Music Assistant during another download, restart it, and confirm stale partial cleanup never removes completed files.

Unmount or deny writes to the NAS cache while leaving the bridge available.
Confirm playback follows the configured remote fallback and no sidecar claims the failed download completed.
Restore the mount and verify a later request retries caching successfully.

Queue a remote SimpMusic result, wait until its resolved stream is within sixty seconds of expiry or use a controlled test double with that expiry, then start playback again.
Confirm the bridge resolves a new URL and Music Assistant does not reuse the expired source.

Run the bridge with an invalid token in the Music Assistant provider configuration and confirm setup fails with an authentication-specific error.
Restore the correct token and confirm setup recovers without recreating the Music Assistant player.

Use a known unplayable candidate or a controlled bridge response to verify it is omitted from search results and cannot enter the queue as an apparently available track.

**Verify**: Partial files never become playable, NAS failure degrades according to policy, cache writes recover, near-expiry streams refresh, invalid authentication is distinguished from bridge unavailability, and unplayable results are rejected.

### Live NAS reboot acceptance (2026-08-26)

The NAS reboot acceptance test was run against `moonscapenas` at `192.168.68.119` after verifying zero cache partial files, healthy ZFS pools, an active and enabled NFS service, the running bridge container, and an autostart-enabled `haos` VM.
The NAS boot ID changed from `61111296-9242-438b-9194-372b62500c50` to `57a61f84-e652-48c0-a3cf-e19bfcc5edb1`, proving that the host reboot completed.
After reboot, ZFS was healthy, NFS was enabled and active with two worker threads, the export was present, the bridge container recovered, all 19 NAS containers were running, and the `haos` VM was running.
The HAOS NFS mount was active and writable at `/media/simpmusic_cache`, and both completed Opus files and sidecars remained present.
The custom add-on retained `boot: auto` while the official add-on retained `boot: manual`.
HA Core required approximately seven minutes to reach `RUNNING`; the Music Assistant add-on loaded the SimpMusic bridge and cache during that interval and the player configuration task succeeded idempotently once the Home Assistant WebSocket became available.
The post-reboot voice request returned `Playing media`, both the native ESPHome player and Music Assistant wrapper entered `playing`, and the cached track SHA-256, size, and mtime were unchanged with no `.part` file.
The ESP32 remained reachable at `192.168.68.136` with zero packet loss, and `ha core check` passed after recovery.

### Step 10: Finish documentation and repository checks

Update `README.md` only if needed to state that the speaker supports Music Assistant playback and to explain the no-AEC limitation during self-playback.
Keep detailed Home Assistant and NAS configuration in `home-assistant/README.md`.
Document that users must have the right to download and retain any cached content and must comply with the source service's terms.
Document manual cache deletion, index reconstruction, disk-space monitoring, and NAS snapshot recovery.
Ensure each full sentence occupies its own Markdown line.

**Verify**: `rtk git diff --check` exits 0.
`rtk git status --short` lists only the in-scope implementation files, diagram, documentation, and plan status update.

## Test plan

| Test | Comparison or falsifier | Pass condition |
|---|---|---|
| Existing production compile | Baseline before changes | Valid YAML and successful build |
| Speaker-only media pipeline | Same file through announcement and media pipelines | Both play without reboot or allocation failure |
| Full firmware stream | Same file and settings as speaker-only spike | Ten minutes without reboot, disconnect, or repeated underrun |
| SimpMusic provider contract | HTTP boundary tests without YouTube | All provider tests and model construction checks pass |
| SimpMusic bridge identity | Expected service name and pinned core revision | Health response matches the deployed bridge and recorded revision |
| SimpMusic live search | `Wheels on the Bus` through the bridge and Music Assistant | At least one preflighted result reaches the Music Assistant queue |
| SimpMusic ranged source | 1,024-byte request against a freshly resolved URL | Source returns HTTP 206 and non-empty audio bytes |
| NAS mount identity | Capacity reported inside Music Assistant versus NAS dataset | Cache path reports NAS capacity and survives HAOS VM restart |
| Cold cache request | Empty cache and live bridge | Playback starts remotely and exactly one background job is created |
| Atomic cache publication | Completed job versus interrupted or invalid job | Only validated audio with a matching sidecar appears under `tracks` |
| Warm cache request | Same title with bridge stopped | Local metadata search succeeds and stream type is `LOCAL_FILE` |
| Concurrent duplicate request | Two cold requests for the same video ID | One download job runs while both playbacks remain available |
| Cache restart recovery | Restart with completed and stale partial files | Completed sidecars rebuild the index and stale partials are safely removed |
| NAS outage and low space | Writable cache versus unavailable or full cache | Remote playback follows policy and no false completion marker is written |
| Stream expiry refresh | Same queued item before and near expiry | Playback receives a newly resolved, unexpired source URL |
| Bridge authentication | Invalid token, then restored token | Authentication-specific setup failure followed by successful recovery |
| Extractor rejection | Known unplayable result or controlled failing response | Failed candidate is absent from playable search results |
| Assist TTS | Working voice response before and after the audio graph change | Response remains audible and amplifier shuts down only when idle |
| Media interruption | Music already playing, then start Assist | Music ducks, TTS plays, and the prior music level returns |
| Idle voice search | One cold and five warm requests for each of two titles | Cold requests stream and cache, while all ten warm requests use local files |
| Playback voice controls | Pause, resume, and stop, five attempts each | Results reported with sample sizes and failures retained |
| Restart recovery | Reboot ESP32 and Home Assistant | One post-restart request succeeds without reconfiguration |

## Done criteria

- [x] Both ESPHome YAML files pass `esphome config` and `esphome compile` with ESPHome 2026.8.0.
- [x] The production application fits the `0x3F0000` factory partition.
- [x] Both firmware applications fit the `0x1E0000` OTA slots and enable the ESPHome OTA platform.
- [x] Separate announcement and media pipelines feed distinct logical mixer inputs.
- [x] Both pipelines use explicit measured buffer sizes rather than the 1,000,000-byte default.
- [x] Voice Assistant outputs through `ha_speaker` and no longer toggles the amplifier directly.
- [x] Voice Assistant ducks the media mixer input during an interaction and restores it on both normal end and error.
- [ ] A ten-minute production stream produces no reboot, allocation failure, watchdog reset, repeated underrun, or repeated API disconnect.
- [x] The SimpMusic bridge builds against explicitly recorded SimpMusic and core revisions.
- [x] The bridge is loopback-only or protected by a bearer token and network ingress controls.
- [x] The bridge health endpoint reports `simpmusic-bridge` and the deployed core revision.
- [x] Provider lint and contract tests pass with the pinned `music-assistant-models` version.
- [x] A live SimpMusic search returns a preflighted result and its audio source accepts byte ranges.
- [x] HAOS mounts the NAS share at `/media/simpmusic_cache`, and a process on the HAOS host can write, flush, rename, and delete a test file there.
- [x] The cache path reports NAS capacity and remains present after an HAOS VM restart.
- [ ] Cold playback starts before the background cache job completes.
- [x] Cache jobs are deduplicated by video ID and never buffer the complete track in memory.
- [x] WebM/Opus sources are validated, losslessly remuxed into Ogg Opus `.opus` files, tagged, and atomically published with a sidecar.
- [x] Partial, invalid, interrupted, or low-space downloads never appear as completed tracks.
- [x] Provider startup reconstructs its completed-cache index from NAS sidecars.
- [x] Cached-title search and `LOCAL_FILE` playback work while the bridge and upstream network are unavailable.
- [x] No separate filesystem provider is configured for the cache directory in the repository or deployment instructions.
- [ ] A near-expiry stream is resolved again before playback rather than reused after expiry.
- [ ] Invalid bridge authentication and bridge unavailability produce distinct, recoverable failures.
- [x] Music Assistant imports the ESPHome speaker and its proxy player is the only Assist-exposed Living Room music target.
- [ ] One cold request and five warm requests play `Wheels on the Bus`, and the same sequence passes for a second title.
- [ ] The selected item appears in the Music Assistant queue and normal pause, resume, stop, and volume controls work.
- [ ] Wake-word behavior during self-playback is reported with a sample size and the front-button fallback remains functional.
- [x] `ha core check` succeeds after the Home Assistant changes.
- [x] No bearer tokens, copyrighted media files, resolved stream URLs, or other provider secrets are committed.
- [x] `rtk git diff --check` exits 0.
- [x] No files outside the in-scope list are modified.
- [ ] `plans/README.md` marks Plan 001 DONE only after all criteria pass.

## STOP conditions

Stop and report instead of improvising if any of the following occurs:

- The current production audio graph or voice-assistant callbacks no longer match the excerpts in this plan.
- The isolated speaker firmware cannot play the same local file through both pipelines.
- The full firmware compiles but reboots, disconnects, or logs allocation failures under a ten-minute stream.
- Increasing a buffer would leave no measured PSRAM headroom for Micro Wake Word and the dual microphones.
- The OTA slots are too small for the compiled application without removing presence, environmental sensing, dual microphones, or on-device wake word.
- The pinned SimpMusic or core revision cannot build the bridge.
- The Music Assistant process cannot obtain verified read-write access to a NAS-backed path beneath `/media`.
- The HAOS mount reports capacity from the VM disk instead of the intended NAS dataset.
- The SimpMusic bridge cannot return at least one preflighted playable result for each test title.
- A freshly resolved SimpMusic URL does not support the ranged HTTP access required by Music Assistant playback.
- A cached request still requires the bridge or upstream network to search or play the completed track.
- WebM/Opus cannot be losslessly remuxed into a local extension supported by Music Assistant.
- Interrupted or concurrent jobs can expose a partial file or false completion sidecar.
- Deploying the bridge would expose an unauthenticated non-loopback listener.
- The chosen packaging cannot satisfy GPL-3.0 source and license obligations.
- The intended downloads or retention policy would violate applicable rights or the source service's terms.
- The imported ESPHome player cannot accept Music Assistant's stream after direct ESPHome media playback has already passed.
- A step's verification fails twice after one evidence-based correction.
- Provider credentials or private media URLs would need to be committed.

## Maintenance notes

The 192,000-byte buffer is a conservative starting point, not a permanent truth.
Change it only from measured underrun and free-memory evidence collected on the full firmware.

Keep Music Assistant responsible for catalog search and queue state.
Keep SimpMusic-specific extraction inside the JVM bridge and its provider-specific HTTP client.
Do not add provider-specific scraping or authentication to the ESP32 or the Jetson voice stack.

Treat resolved stream URLs as ephemeral secrets and never persist them in configuration, logs, or repository fixtures.
Treat the audio file and its sidecar as one committed cache entry, with the sidecar written last and used as the sole completion marker.
Keep `_partial` and `tracks` on the same NAS mount so publication never crosses filesystems.
Monitor NAS free space and cache-job failures, but require an explicit retention policy before adding automatic eviction.
When a completed track is manually deleted, remove its sidecar in the same operation or let the next startup discard the orphaned index entry.
Pin the SimpMusic app and core revisions for every deployment and rerun the live search, ranged-source, and expiry-refresh checks before upgrading either revision.
Track bridge search latency, rejected candidates, resolution failures, cache hits, cache misses, download failures, bytes written, remux failures, low-space skips, and stream refreshes as separate metrics.
The existing one-run result proves the path is possible but provides no stable success-rate or latency estimate.

The device has no acoustic echo cancellation.
Playback-start commands from idle should be reliable, while wake-word performance during loud music must remain a separately measured capability.

When ESPHome audio components change, re-run the controlled same-file comparison in both `speaker-music-test.yaml` and `voice-presence-s3-4mb.yaml` before accepting a regression fix.
