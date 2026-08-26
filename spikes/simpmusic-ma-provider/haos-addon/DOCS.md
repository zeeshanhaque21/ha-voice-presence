# Music Assistant with SimpMusic

This local HAOS add-on packages Music Assistant 2.9.13 with the experimental SimpMusic provider from this repository.

Deploy or rebuild it from the repository root with `task simpmusic:addon:deploy`.

Keep the official Music Assistant add-on installed until this add-on passes its build and provider-loading checks.
The two add-ons use the same host ports and must not run simultaneously.

Configure the provider after starting the add-on:

- Set the bridge URL to `http://192.168.68.119:8098`.
- Read the bridge bearer token from the NAS deployment secret.
- Enable the cache.
- Set the cache root to `/media/simpmusic_cache`.
- Keep download concurrency at one.
- Keep remote fallback enabled.

The HAOS network mount named `simpmusic_cache` maps the NAS dataset into the add-on at `/media/simpmusic_cache`.
Do not use a path on the HAOS system disk as the cache root.
