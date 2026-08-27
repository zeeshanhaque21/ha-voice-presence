# Home Assistant voice and music configuration

The ESP32 device is assigned to the `Living Room` area in Home Assistant.
Music Assistant owns catalog search, queues, and playback control.
The experimental SimpMusic provider resolves remote tracks and keeps completed copies on NAS-backed HAOS media storage.

The first installation of the OTA-capable firmware must use USB to replace the device's factory-only partition table.
Later firmware updates can use ESPHome Device Builder over Wi-Fi.

## Provision the NAS cache

Create a dedicated dataset or share on the NAS for the music cache.
In Home Assistant, open **Settings > System > Storage** and add the share as network storage with usage **Media** and name `simpmusic-cache`.
Use SMB 3 or newer, or use NFS.
HAOS exposes the mounted share to applications at `/media/simpmusic-cache`.

Verify the path from inside the Music Assistant application before enabling the cache:

```bash
test -d /media/simpmusic-cache
test -w /media/simpmusic-cache
df -h /media/simpmusic-cache
```

The reported capacity must match the NAS dataset rather than the HAOS VM system disk.
The provider also performs a startup write, flush, atomic rename, and delete probe in this directory.
Provider setup fails, or falls back to remote playback when configured to do so, if that probe fails.

## Deploy the SimpMusic bridge and provider

Follow [`../spikes/simpmusic-ma-provider/deploy/README.md`](../spikes/simpmusic-ma-provider/deploy/README.md) to run the pinned bridge on the NAS.
Use anonymous YouTube access for the first release.
Do not configure a YouTube cookie file.
Protect every non-loopback bridge listener with a strong bearer token and network rules that admit only Music Assistant.

Install `spikes/simpmusic-ma-provider/provider/simpmusic` in the Music Assistant server and add the `SimpMusic Bridge` music provider.
Configure the bridge URL reachable from Music Assistant, its bearer token, cache enabled, cache root `/media/simpmusic-cache`, one download at a time, and the desired minimum free-space threshold.
Do not add `/media/simpmusic-cache` as a second Music Assistant filesystem provider in the first release because that can create duplicate library entries.

Successful setup logs the cache path plus its total and free capacity.
The first request streams the remote result immediately and schedules one background cache job.
Later searches prefer the completed sidecar-backed entry and return a local file without calling the bridge or YouTube.

## Route Music Assistant to the ESPHome speaker

Install the official Music Assistant integration in Home Assistant.
In Music Assistant, add the Home Assistant plugin provider and then add the Home Assistant Media Players player provider.
Select the original ESPHome `Speaker` entity created by `voice-presence-s3-4mb.yaml`.
Music Assistant creates a proxy media-player entity for the imported player.

Assign the Music Assistant proxy entity to the `Living Room` area and expose that proxy to Assist.
Hide the original ESPHome player from Assist while keeping it enabled for Music Assistant.
This leaves one Assist-exposed music target in the room and prevents ambiguous routing.

Entity IDs are assigned by the live Home Assistant instance.
Copy the original and proxy entity IDs from **Settings > Devices & services > Entities** after discovery and record them in the deployment notes rather than guessing them in source control.

## Validate search and playback

Use Home Assistant Developer Tools to search Music Assistant for `Wheels on the Bus` before testing voice.
Record the selected title, artist, provider mapping, and Music Assistant URI because several recordings can share the same title.
Send that result to the Music Assistant proxy player and confirm the selected item appears in the queue and reaches the ESPHome speaker.

Then test the built-in Assist media intent with `Hey Jarvis, play Wheels on the Bus`.
Do not add a custom sentence for general music search unless `HassMediaSearchAndPlay` fails with the installed Home Assistant language pack.
Test pause, resume, stop, and volume while the Music Assistant proxy is the only Assist-exposed Living Room player.

During an Assist interaction, the ESPHome mixer reduces music by 30 dB over 100 ms.
It restores the previous music path to 0 dB over 300 ms when the interaction ends or errors.
The voice callbacks do not pause, resume, or directly switch the amplifier.

## Prove cold and warm cache behavior

Start with no completed sidecar for the selected video ID and make one voice request.
Confirm remote playback begins before the background download completes and that work-in-progress files remain under `_partial`.
Wait for the tagged Ogg Opus audio and JSON sidecar to appear under `tracks`.

Stop the bridge without unmounting the NAS and repeat the same request.
The cached metadata search and local playback must work without bridge or upstream access.
Repeat the cold-to-warm sequence for a second title, then reboot Home Assistant and verify a cached request still works after index reconstruction.

This hardware has no acoustic echo cancellation.
Measure wake-word behavior during speaker playback separately and retain the front button as the interruption fallback.

## Deterministic aliases

Use the built-in free-form search for normal requests.
If one phrase must always select a specific recording, create a separate Home Assistant sentence or script that plays the recorded Music Assistant provider URI.
Keep that exact alias separate from general search ranking.

The sentence `play [the] wheels on the bus` is pinned to the Super Simple Songs recording with Music Assistant URI `simpmusic--iSLVzMSM://track/BEO86-RwjZk`.
The sentence definition lives in `custom_sentences/en/s3_voice_music.yaml`, and `packages/s3_voice_music.yaml` routes its custom intent to the Living Room Music Assistant proxy player.
Deploy both owned files, validate the complete Home Assistant configuration, and restart Core with:

```bash
task ha:voice:deploy
```

The task inspects and stops active playback before the Core restart, copies only these two repository-owned files, and adds an idempotent named package include under the existing `homeassistant.packages` mapping.
It preserves a backup of `configuration.yaml`, restores that backup if `ha core check` fails, and waits for Core to return to the running state after successful validation.

The custom sentence in `custom_sentences/en/s3_voice_volume.yaml` maps unqualified commands such as `set volume to 50 percent` to media players in the Living Room area.
It uses Home Assistant's native `HassSetVolume` intent, including spoken-number parsing from zero through one hundred.
Deploy the sentence file to `/config/custom_sentences/en/s3_voice_volume.yaml` on the Home Assistant host.
Run `ha core check`, then reload the Conversation integration or restart Home Assistant.

## Cache operations and rights

Delete a cached track's audio file and matching sidecar together when removing it manually.
The provider rebuilds its in-memory index from valid completed sidecars at startup and ignores orphaned or size-mismatched entries.
Monitor NAS free space and provider cache failures.
The first release intentionally has no automatic eviction policy.
Restore the cache from NAS snapshots when needed, or allow it to be rebuilt from future authorized requests.

Users must have the right to download and retain cached content and must comply with the source service's terms.
Never store bridge bearer tokens, resolved source URLs, YouTube cookies, or copyrighted recordings in this repository.
