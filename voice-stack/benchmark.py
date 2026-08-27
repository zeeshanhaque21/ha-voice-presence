import argparse
import json
import resource
import statistics
import time
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx


def load_wav(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as wav_file:
        if wav_file.getnchannels() != 1 or wav_file.getsampwidth() != 2:
            raise ValueError("benchmark WAV must be mono PCM16")
        sample_rate = wav_file.getframerate()
        samples = np.frombuffer(
            wav_file.readframes(wav_file.getnframes()), dtype=np.int16
        )
    return sample_rate, samples.astype(np.float32) / 32768.0


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = round((len(ordered) - 1) * fraction)
    return ordered[index]


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "min_ms": round(min(values) * 1000, 2),
        "p50_ms": round(statistics.median(values) * 1000, 2),
        "p95_ms": round(percentile(values, 0.95) * 1000, 2),
        "max_ms": round(max(values) * 1000, 2),
    }


def build_stt(model_dir: Path, threads: int, provider: str):
    return sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
        model=str(model_dir / "model.int8.onnx"),
        tokens=str(model_dir / "tokens.txt"),
        num_threads=threads,
        provider=provider,
    )


def build_tts(model_dir: Path, model_name: str, threads: int, provider: str):
    kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
        model=str(model_dir / model_name),
        voices=str(model_dir / "voices.bin"),
        tokens=str(model_dir / "tokens.txt"),
        lexicon=",".join(
            [
                str(model_dir / "lexicon-us-en.txt"),
                str(model_dir / "lexicon-zh.txt"),
            ]
        ),
        data_dir=str(model_dir / "espeak-ng-data"),
        lang="en-us",
    )
    model = sherpa_onnx.OfflineTtsModelConfig(
        kokoro=kokoro,
        num_threads=threads,
        provider=provider,
        debug=False,
    )
    return sherpa_onnx.OfflineTts(
        sherpa_onnx.OfflineTtsConfig(model=model, max_num_sentences=1)
    )


def transcribe(recognizer, sample_rate: int, samples: np.ndarray) -> str:
    stream = recognizer.create_stream()
    stream.accept_waveform(sample_rate, samples)
    recognizer.decode_stream(stream)
    return stream.result.text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", type=Path, default=Path("/models"))
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--provider", default="cpu")
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--sid", type=int, default=3)
    parser.add_argument("--text", default="The garage light is now off.")
    parser.add_argument(
        "--tts-model-dir",
        default="kokoro-int8-multi-lang-v1_1",
    )
    parser.add_argument("--tts-model-name", default="model.int8.onnx")
    args = parser.parse_args()

    stt_dir = args.models / "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8"
    tts_dir = args.models / args.tts_model_dir
    sample_rate, samples = load_wav(stt_dir / "test_wavs" / "0.wav")

    load_started = time.perf_counter()
    recognizer = build_stt(stt_dir, args.threads, args.provider)
    stt_load_seconds = time.perf_counter() - load_started

    load_started = time.perf_counter()
    tts = build_tts(
        tts_dir,
        args.tts_model_name,
        args.threads,
        args.provider,
    )
    tts_load_seconds = time.perf_counter() - load_started

    transcribe(recognizer, sample_rate, samples)
    tts.generate(args.text, sid=args.sid, speed=1.0)

    stt_times = []
    transcript = ""
    for _ in range(args.iterations):
        started = time.perf_counter()
        transcript = transcribe(recognizer, sample_rate, samples)
        stt_times.append(time.perf_counter() - started)

    tts_times = []
    tts_first_chunk_times = []
    tts_first_chunk_samples = []
    tts_callback_counts = []
    generated = None
    for _ in range(args.iterations):
        started = time.perf_counter()
        first_chunk_seconds = None
        first_chunk_sample_count = 0
        callback_count = 0

        def on_audio(
            chunk: np.ndarray, _progress: float, iteration_started: float = started
        ) -> int:
            nonlocal first_chunk_seconds, first_chunk_sample_count, callback_count
            callback_count += 1
            if first_chunk_seconds is None and len(chunk):
                first_chunk_seconds = time.perf_counter() - iteration_started
                first_chunk_sample_count = len(chunk)
            return 0

        generated = tts.generate(
            args.text,
            sid=args.sid,
            speed=1.0,
            callback=on_audio,
        )
        tts_times.append(time.perf_counter() - started)
        if first_chunk_seconds is not None:
            tts_first_chunk_times.append(first_chunk_seconds)
            tts_first_chunk_samples.append(first_chunk_sample_count)
        tts_callback_counts.append(callback_count)

    audio_seconds = len(generated.samples) / generated.sample_rate
    result = {
        "provider": args.provider,
        "threads": args.threads,
        "iterations": args.iterations,
        "tts_model": str(tts_dir / args.tts_model_name),
        "peak_rss_mb": round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
        ),
        "stt": {
            "load_ms": round(stt_load_seconds * 1000, 2),
            "audio_seconds": round(len(samples) / sample_rate, 3),
            "transcript": transcript,
            **summarize(stt_times),
        },
        "tts": {
            "load_ms": round(tts_load_seconds * 1000, 2),
            "text": args.text,
            "audio_seconds": round(audio_seconds, 3),
            "sample_rate": generated.sample_rate,
            "p50_rtf": round(statistics.median(tts_times) / audio_seconds, 4),
            "first_chunk": {
                **summarize(tts_first_chunk_times),
                "median_samples": round(statistics.median(tts_first_chunk_samples)),
                "median_audio_ms": round(
                    statistics.median(tts_first_chunk_samples)
                    / generated.sample_rate
                    * 1000,
                    2,
                ),
                "median_callback_count": round(statistics.median(tts_callback_counts)),
            },
            **summarize(tts_times),
        },
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
