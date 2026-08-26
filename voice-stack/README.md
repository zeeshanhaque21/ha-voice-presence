# Jetson voice stack

This service exposes Sherpa-ONNX Parakeet TDT 110M speech recognition and Kokoro 82M speech synthesis through one Wyoming endpoint on TCP port 10200.
Kokoro v1.0 uses the British English `bf_emma` voice by default (speaker ID 21).

The measured fast configuration uses CPU for Parakeet and CUDA for the non-quantized Kokoro model.
Both models load once in one Python process and are warmed before the Wyoming port opens.

## Runtime layout

- `ha-voice-stack` is the always-warm Wyoming container.
- `llama-swap` preserves the existing OpenAI-compatible API on port 9379.
- `lrt-backend` is the LiteRT-LM container started only when a request selects `e4b-full`.
- Starting LiteRT-LM stops the voice container because both warm GPU workloads exceed the Jetson's shared memory.
- One second after the LiteRT-LM request finishes, llama-swap stops LiteRT-LM and starts the voice container again.
- The start and stop wrappers verify container state before every stop operation.

## Model mount

The container expects `/models` to contain:

- `sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8/model.int8.onnx`
- `kokoro-multi-lang-v1_0/model.onnx`

## Build

The CUDA-enabled Sherpa benchmark image is the build base:

```sh
docker build -f Dockerfile.gpu-benchmark -t ha-voice-sherpa-bench:gpu-v1 .
docker build -f Dockerfile -t ha-voice-stack:gpu-v1 .
```

## Smoke test

Run `smoke_test.py` from the service image against a running server.
It verifies discovery, transcription, and synthesized PCM audio.
