import argparse
import asyncio
import wave
from pathlib import Path

from wyoming.asr import Transcript, Transcribe
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.event import async_read_event, async_write_event
from wyoming.info import Describe, Info
from wyoming.tts import Synthesize, SynthesizeVoice


async def run(args) -> None:
    reader, writer = await asyncio.open_connection(args.host, args.port)
    try:
        await async_write_event(Describe().event(), writer)
        event = await async_read_event(reader)
        assert event is not None and Info.is_type(event.type), event
        info = Info.from_event(event)
        assert info.asr and info.tts
        speakers = info.tts[0].voices[0].speakers
        assert speakers and speakers[0].name == args.speaker, speakers

        with wave.open(str(args.wav), "rb") as wav_file:
            rate = wav_file.getframerate()
            width = wav_file.getsampwidth()
            channels = wav_file.getnchannels()
            audio = wav_file.readframes(wav_file.getnframes())

        await async_write_event(Transcribe(language="en").event(), writer)
        await async_write_event(
            AudioStart(rate=rate, width=width, channels=channels).event(),
            writer,
        )
        for offset in range(0, len(audio), 3200):
            await async_write_event(
                AudioChunk(
                    audio=audio[offset : offset + 3200],
                    rate=rate,
                    width=width,
                    channels=channels,
                ).event(),
                writer,
            )
        await async_write_event(AudioStop().event(), writer)
        event = await async_read_event(reader)
        assert event is not None and Transcript.is_type(event.type), event
        transcript = Transcript.from_event(event).text
        assert "portrait" in transcript.lower(), transcript

        await async_write_event(
            Synthesize(
                text=args.text,
                voice=SynthesizeVoice(
                    name="kokoro",
                    speaker=args.requested_speaker,
                ),
            ).event(),
            writer,
        )
        output_rate = 0
        output_audio = bytearray()
        while True:
            event = await async_read_event(reader)
            assert event is not None
            if AudioStart.is_type(event.type):
                output_rate = AudioStart.from_event(event).rate
            elif AudioChunk.is_type(event.type):
                output_audio.extend(AudioChunk.from_event(event).audio)
            elif AudioStop.is_type(event.type):
                break

        assert output_rate == 24000, output_rate
        assert len(output_audio) > output_rate * 2 // 2
        print(
            f"ok transcript={transcript!r} "
            f"tts_seconds={len(output_audio) / (output_rate * 2):.3f}"
        )
    finally:
        writer.close()
        await writer.wait_closed()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=10200)
    parser.add_argument(
        "--wav",
        type=Path,
        default=Path(
            "/models/"
            "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8/"
            "test_wavs/0.wav"
        ),
    )
    parser.add_argument("--text", default="The garage light is now off.")
    parser.add_argument("--speaker", default="21")
    parser.add_argument("--requested-speaker", default="3")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
