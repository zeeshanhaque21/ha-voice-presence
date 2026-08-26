#!/bin/sh
set -eu

if [ "$(docker inspect lrt-backend --format '{{.State.Running}}')" = "true" ]; then
    docker stop -t 20 lrt-backend >/dev/null
fi

if [ "$(docker inspect ha-voice-stack --format '{{.State.Running}}')" != "true" ]; then
    docker start ha-voice-stack >/dev/null
fi
