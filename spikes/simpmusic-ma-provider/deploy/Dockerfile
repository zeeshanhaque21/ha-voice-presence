FROM eclipse-temurin:21-jdk-jammy AS build

ARG SIMPMUSIC_COMMIT=88749c519f489f7bb6b00dfbf399aae5850c8133
ARG SIMPMUSIC_CORE_COMMIT=7fa181254ac7ba80d4aa17a5552d1024808c5097

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/maxrave-dev/SimpMusic.git /src/SimpMusic \
    && git -C /src/SimpMusic checkout "$SIMPMUSIC_COMMIT" \
    && git -C /src/SimpMusic submodule update --init core \
    && test "$(git -C /src/SimpMusic/core rev-parse HEAD)" = "$SIMPMUSIC_CORE_COMMIT"

COPY bridge /src/SimpMusic/simpmusicBridge

ENV SIMPMUSIC_BRIDGE_DIR=/src/SimpMusic/simpmusicBridge

RUN cd /src/SimpMusic \
    && ./gradlew --no-daemon \
        --init-script /src/SimpMusic/simpmusicBridge/include-bridge.init.gradle \
        :simpmusicBridge:test \
        :simpmusicBridge:installDist

FROM eclipse-temurin:21-jre-jammy

RUN useradd --create-home --uid 10001 simpmusic

COPY --from=build /src/SimpMusic/simpmusicBridge/build/install/simpmusicBridge /opt/simpmusic-bridge

USER simpmusic
EXPOSE 8098

ENV SIMPMUSIC_BRIDGE_HOST=0.0.0.0
ENV SIMPMUSIC_BRIDGE_PORT=8098
ENV SIMPMUSIC_CORE_COMMIT=7fa181254ac7ba80d4aa17a5552d1024808c5097

ENTRYPOINT ["/opt/simpmusic-bridge/bin/simpmusicBridge"]
