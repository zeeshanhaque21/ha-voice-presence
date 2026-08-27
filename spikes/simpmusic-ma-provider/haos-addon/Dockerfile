FROM ghcr.io/music-assistant/server:2.9.13@sha256:5ded610a2804fb7a973d2cbe390df09ceb67f0d7f603bcacd21ebaaa5a8a9b62

COPY simpmusic /tmp/simpmusic-provider

RUN /app/venv/bin/python -c \
    "import music_assistant, pathlib, shutil; root = pathlib.Path(music_assistant.__file__).parent; shutil.copytree('/tmp/simpmusic-provider', root / 'providers' / 'simpmusic')" \
    && /app/venv/bin/python -m compileall -q /app/venv/lib/python3.14/site-packages/music_assistant/providers/simpmusic \
    && rm -rf /tmp/simpmusic-provider

