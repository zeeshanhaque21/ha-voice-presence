# SimpMusic bridge deployment

Run the bridge on the NAS or another container host that Music Assistant can reach.

The bridge does not store downloaded music.
The Music Assistant provider writes completed tracks to the HAOS media mount described below.

## Start the bridge

Create `deploy/secrets/simpmusic_bridge_token.txt` with a strong random token and restrict the file to its owner.
The `deploy/secrets` directory is ignored by Git.

Set `SIMPMUSIC_BRIDGE_BIND_ADDRESS` to the NAS address reachable from the HAOS VM.
Leaving it unset binds the published port to loopback only.

From the `deploy` directory, run:

```sh
docker compose build
SIMPMUSIC_BRIDGE_BIND_ADDRESS=192.168.1.10 docker compose up -d
```

Replace `192.168.1.10` with the NAS address on the Home Assistant network.
Restrict TCP port 8098 so only the HAOS VM can connect.

The image build pins SimpMusic commit `88749c519f489f7bb6b00dfbf399aae5850c8133` and core commit `7fa181254ac7ba80d4aa17a5552d1024808c5097`.
The build fails if the core submodule does not resolve to the pinned commit.

## Provision persistent media in HAOS

In Home Assistant, open **Settings > System > Storage > Add network storage**.

Add the NAS dataset over NFS or CIFS with usage **Media** and the name `simpmusic_cache`.
HAOS exposes that storage to Home Assistant applications at `/media/simpmusic_cache`.

Verify the mount reports the NAS dataset capacity from inside the Music Assistant environment before enabling downloads.
Do not continue if `/media/simpmusic_cache` resolves to the HAOS VM system disk.

Configure the Music Assistant provider with:

- Bridge URL: `http://<nas-address>:8098`
- Bridge bearer token: the contents of `simpmusic_bridge_token.txt`
- Cache enabled: true
- Cache root: `/media/simpmusic_cache`
- Download concurrency: 1
- Remote fallback: true

The provider creates `_partial` and `tracks` below the cache root.
Provider startup writes and flushes a small probe file, atomically renames it inside the root, deletes it, and logs total and free capacity.
Treat a failed probe or capacity that matches the HAOS VM disk as a mount failure.
Only files with a completed metadata sidecar are eligible for local playback.

## Authentication boundary

YouTube playback is anonymous in this release.
The bridge refuses `SIMPMUSIC_YOUTUBE_COOKIE_FILE` because the pinned SimpMusic core can expose authenticated request headers in logs.
Do not place Google cookies, passwords, or exported browser sessions in the compose configuration.

The bridge bearer token authenticates Music Assistant to the local bridge only.
It is not a Google or YouTube credential.

## Operations

Use `/v1/health` with the bearer token to verify the service, pinned core revision, and anonymous YouTube mode.

Cached tracks remain playable when the bridge or YouTube is unavailable.
Delete a track's audio file and matching sidecar together when manually removing it from the cache.
The provider reconstructs its in-memory index from completed sidecars after restart.

Snapshot the NAS dataset according to the NAS retention policy.
Users must have the right to download and retain cached content and must comply with the source service's terms.
