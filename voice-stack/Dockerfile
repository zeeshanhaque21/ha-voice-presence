FROM ha-voice-sherpa-bench:gpu-v1

RUN python3 -m pip install --no-cache-dir wyoming==1.10.0

WORKDIR /app
COPY server.py smoke_test.py /app/

EXPOSE 10200

HEALTHCHECK --interval=10s --timeout=2s --start-period=30s --retries=3 \
    CMD python3 -c "import socket; socket.create_connection(('127.0.0.1', 10200), 2).close()"

ENTRYPOINT ["python3", "/app/server.py"]
