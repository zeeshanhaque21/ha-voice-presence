import argparse
import asyncio
import logging
import signal
import threading
import time
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioChunkConverter, AudioStart, AudioStop
from wyoming.event import Event
from wyoming.info import (
    AsrModel,
    AsrProgram,
    Attribution,
    Describe,
    Info,
    TtsProgram,
    TtsVoice,
    TtsVoiceSpeaker,
)
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import (
    Synthesize,
    SynthesizeChunk,
    SynthesizeStart,
    SynthesizeStop,
    SynthesizeStopped,
)

_LOGGER = logging.getLogger("voice_stack")

DEFAULT_KOKORO_MODEL = "kokoro-multi-lang-v1_0"
DEFAULT_KOKORO_VOICE = "bf_emma"
DEFAULT_KOKORO_SPEAKER_ID = 21


class VoiceModels:
    def __init__(
        self,
        models_dir: Path,
        stt_threads: int,
        stt_provider: str,
        tts_threads: int,
        tts_provider: str,
        tts_model: str,
        default_speaker_id: int,
    ) -> None:
        self.models_dir = models_dir
        self.default_speaker_id = default_speaker_id
        self.stt_dir = (
            models_dir / "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8"
        )
        self.tts_dir = models_dir / tts_model
        self._stt_lock = threading.Lock()
        self._tts_lock = threading.Lock()

        started = time.perf_counter()
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(self.stt_dir / "model.int8.onnx"),
            tokens=str(self.stt_dir / "tokens.txt"),
            num_threads=stt_threads,
            provider=stt_provider,
        )
        _LOGGER.info(
            "Loaded Parakeet on %s in %.2f seconds",
            stt_provider,
            time.perf_counter() - started,
        )

        kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=str(self.tts_dir / "model.onnx"),
            voices=str(self.tts_dir / "voices.bin"),
            tokens=str(self.tts_dir / "tokens.txt"),
            lexicon=str(self.tts_dir / "lexicon-us-en.txt"),
            data_dir=str(self.tts_dir / "espeak-ng-data"),
            lang="en-us",
        )
        tts_model_config = sherpa_onnx.OfflineTtsModelConfig(
            kokoro=kokoro,
            num_threads=tts_threads,
            provider=tts_provider,
            debug=False,
        )
        started = time.perf_counter()
        self.tts = sherpa_onnx.OfflineTts(
            sherpa_onnx.OfflineTtsConfig(
                model=tts_model_config,
                max_num_sentences=1,
            )
        )
        _LOGGER.info(
            "Loaded Kokoro model %s on %s in %.2f seconds",
            tts_model,
            tts_provider,
            time.perf_counter() - started,
        )

    def transcribe(self, sample_rate: int, samples: np.ndarray) -> str:
        with self._stt_lock:
            stream = self.recognizer.create_stream()
            stream.accept_waveform(sample_rate, samples)
            self.recognizer.decode_stream(stream)
            return stream.result.text

    def synthesize(self, text: str, speaker_id: int) -> tuple[int, np.ndarray]:
        with self._tts_lock:
            audio = self.tts.generate(text, sid=speaker_id, speed=1.0)
            samples = np.asarray(audio.samples, dtype=np.float32)
            return audio.sample_rate, samples

    def warm(self) -> None:
        wav_path = self.stt_dir / "test_wavs" / "0.wav"
        with wave.open(str(wav_path), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
            samples = (
                np.frombuffer(
                    wav_file.readframes(wav_file.getnframes()),
                    dtype=np.int16,
                ).astype(np.float32)
                / 32768.0
            )

        started = time.perf_counter()
        transcript = self.transcribe(sample_rate, samples)
        stt_seconds = time.perf_counter() - started
        started = time.perf_counter()
        self.synthesize("Voice assistant ready.", self.default_speaker_id)
        tts_seconds = time.perf_counter() - started
        _LOGGER.info(
            "Warm-up complete: STT %.3f seconds, TTS %.3f seconds, transcript=%r",
            stt_seconds,
            tts_seconds,
            transcript,
        )


class VoiceEventHandler(AsyncEventHandler):
    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        models: VoiceModels,
        service_info: Info,
        output_chunk_ms: int,
    ) -> None:
        super().__init__(reader, writer)
        self.models = models
        self.service_info = service_info
        self.output_chunk_ms = output_chunk_ms
        self.audio_converter = AudioChunkConverter(rate=16000, width=2, channels=1)
        self.audio_bytes = bytearray()
        self.transcribe_context = None
        self.streaming_text: list[str] = []
        self.streaming_voice = None

    async def handle_event(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(self.service_info.event())
            return True

        if Transcribe.is_type(event.type):
            request = Transcribe.from_event(event)
            self.transcribe_context = request.context
            self.audio_converter = AudioChunkConverter(rate=16000, width=2, channels=1)
            self.audio_bytes.clear()
            return True

        if AudioStart.is_type(event.type):
            self.audio_converter = AudioChunkConverter(rate=16000, width=2, channels=1)
            self.audio_bytes.clear()
            return True

        if AudioChunk.is_type(event.type):
            chunk = self.audio_converter.convert(AudioChunk.from_event(event))
            self.audio_bytes.extend(chunk.audio)
            return True

        if AudioStop.is_type(event.type):
            await self._finish_transcription()
            return True

        if Synthesize.is_type(event.type):
            request = Synthesize.from_event(event)
            await self._synthesize(request.text, request.voice)
            return True

        if SynthesizeStart.is_type(event.type):
            request = SynthesizeStart.from_event(event)
            self.streaming_text.clear()
            self.streaming_voice = request.voice
            return True

        if SynthesizeChunk.is_type(event.type):
            self.streaming_text.append(SynthesizeChunk.from_event(event).text)
            return True

        if SynthesizeStop.is_type(event.type):
            await self._synthesize("".join(self.streaming_text), self.streaming_voice)
            await self.write_event(SynthesizeStopped().event())
            return True

        return True

    async def _finish_transcription(self) -> None:
        samples = np.frombuffer(self.audio_bytes, dtype=np.int16).astype(np.float32)
        samples /= 32768.0
        started = time.perf_counter()
        text = await asyncio.to_thread(self.models.transcribe, 16000, samples)
        _LOGGER.info(
            "Transcribed %.2f seconds of audio in %.3f seconds: %r",
            len(samples) / 16000,
            time.perf_counter() - started,
            text,
        )
        await self.write_event(
            Transcript(
                text=text,
                language="en",
                context=self.transcribe_context,
            ).event()
        )
        self.audio_bytes.clear()

    async def _synthesize(self, text: str, voice) -> None:
        speaker_id = self.models.default_speaker_id
        if (voice is not None) and voice.speaker and voice.speaker != str(speaker_id):
            _LOGGER.info(
                "Forcing configured Kokoro speaker %d instead of requested speaker %s",
                speaker_id,
                voice.speaker,
            )

        started = time.perf_counter()
        sample_rate, samples = await asyncio.to_thread(
            self.models.synthesize,
            text,
            speaker_id,
        )
        elapsed = time.perf_counter() - started
        pcm = (
            np.clip(samples * 32767.0, -32768.0, 32767.0)
            .astype("<i2", copy=False)
            .tobytes()
        )
        _LOGGER.info(
            "Synthesized %d characters with speaker %d into %.2f seconds of audio in %.3f seconds",
            len(text),
            speaker_id,
            len(samples) / sample_rate,
            elapsed,
        )

        await self.write_event(
            AudioStart(rate=sample_rate, width=2, channels=1).event()
        )
        chunk_bytes = max(2, sample_rate * 2 * self.output_chunk_ms // 1000)
        for offset in range(0, len(pcm), chunk_bytes):
            await self.write_event(
                AudioChunk(
                    audio=pcm[offset : offset + chunk_bytes],
                    rate=sample_rate,
                    width=2,
                    channels=1,
                ).event()
            )
        await self.write_event(AudioStop().event())


def build_service_info(default_speaker_id: int) -> Info:
    sherpa = Attribution(
        name="sherpa-onnx",
        url="https://github.com/k2-fsa/sherpa-onnx",
    )
    return Info(
        asr=[
            AsrProgram(
                name="sherpa-onnx",
                attribution=sherpa,
                installed=True,
                description="Low-latency local speech recognition",
                version="1.13.6",
                models=[
                    AsrModel(
                        name="parakeet-tdt-0.11b",
                        attribution=Attribution(
                            name="NVIDIA",
                            url="https://huggingface.co/nvidia/parakeet-tdt_ctc-110m",
                        ),
                        installed=True,
                        description="Parakeet TDT CTC 110M int8",
                        version="36000",
                        languages=["en"],
                    )
                ],
                supports_transcript_streaming=False,
                requires_external_vad=True,
            )
        ],
        tts=[
            TtsProgram(
                name="sherpa-onnx",
                attribution=sherpa,
                installed=True,
                description="Low-latency local text to speech",
                version="1.13.6",
                voices=[
                    TtsVoice(
                        name="kokoro",
                        attribution=Attribution(
                            name="hexgrad",
                            url="https://huggingface.co/hexgrad/Kokoro-82M",
                        ),
                        installed=True,
                        description=f"Kokoro 82M v1.0 - {DEFAULT_KOKORO_VOICE}",
                        version="1.0",
                        languages=["en"],
                        speakers=[TtsVoiceSpeaker(name=str(default_speaker_id))],
                    )
                ],
                supports_synthesize_streaming=False,
            )
        ],
    )


async def serve(args, models: VoiceModels) -> None:
    service_info = build_service_info(args.speaker_id)
    server = AsyncServer.from_uri(args.uri)
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    await server.start(
        lambda reader, writer: VoiceEventHandler(
            reader,
            writer,
            models,
            service_info,
            args.output_chunk_ms,
        )
    )
    _LOGGER.info("Wyoming ASR/TTS ready on %s", args.uri)
    await stop_event.wait()
    await server.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--uri", default="tcp://0.0.0.0:10200")
    parser.add_argument("--models", type=Path, default=Path("/models"))
    parser.add_argument("--stt-threads", type=int, default=4)
    parser.add_argument("--stt-provider", default="cpu")
    parser.add_argument("--tts-threads", type=int, default=2)
    parser.add_argument("--tts-provider", default="cuda")
    parser.add_argument("--tts-model", default=DEFAULT_KOKORO_MODEL)
    parser.add_argument("--speaker-id", type=int, default=DEFAULT_KOKORO_SPEAKER_ID)
    parser.add_argument("--output-chunk-ms", type=int, default=100)
    parser.add_argument("--skip-warmup", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper()),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    models = VoiceModels(
        models_dir=args.models,
        stt_threads=args.stt_threads,
        stt_provider=args.stt_provider,
        tts_threads=args.tts_threads,
        tts_provider=args.tts_provider,
        tts_model=args.tts_model,
        default_speaker_id=args.speaker_id,
    )
    if not args.skip_warmup:
        models.warm()
    asyncio.run(serve(args, models))


if __name__ == "__main__":
    main()
