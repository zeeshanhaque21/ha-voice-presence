#!/bin/sh
set -eu

if [ "$(docker inspect ha-voice-stack --format '{{.State.Running}}')" = "true" ]; then
    docker stop -t 10 ha-voice-stack >/dev/null
fi

exec docker start -a lrt-backend
