"""Structural contracts for the ESPHome voice and music audio graph."""

from __future__ import annotations

import csv
import unittest
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]


class ESPHomeLoader(yaml.SafeLoader):
    """Load ESPHome tags without resolving secrets or compiling lambdas."""


def _construct_esphome_tag(
    loader: ESPHomeLoader, _tag_suffix: str, node: yaml.Node
) -> Any:
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return loader.construct_mapping(node)


ESPHomeLoader.add_multi_constructor("!", _construct_esphome_tag)


def _load_config(filename: str) -> dict[str, Any]:
    with (ROOT / filename).open(encoding="utf-8") as source:
        return yaml.load(source, Loader=ESPHomeLoader)


def _component_by_id(
    components: list[dict[str, Any]], component_id: str
) -> dict[str, Any]:
    return next(
        component for component in components if component.get("id") == component_id
    )


class MusicAudioGraphTests(unittest.TestCase):
    """Keep the speaker graph compatible with music and voice announcements."""

    def assert_audio_graph(self, filename: str, prefix: str, physical_id: str) -> None:
        config = _load_config(filename)
        speakers = config["speaker"]
        physical = _component_by_id(speakers, physical_id)
        mixer = _component_by_id(speakers, f"{prefix}_audio_mixer")
        announcement = _component_by_id(speakers, f"{prefix}_announcement_resampler")
        media = _component_by_id(speakers, f"{prefix}_media_resampler")

        self.assertEqual(physical["platform"], "i2s_audio")
        self.assertEqual(physical["sample_rate"], 48000)
        self.assertEqual(physical["channel"], "mono")
        self.assertEqual(physical["bits_per_sample"], "16bit")

        self.assertEqual(mixer["platform"], "mixer")
        self.assertEqual(mixer["output_speaker"], physical_id)
        self.assertEqual(
            [source["id"] for source in mixer["source_speakers"]],
            [f"{prefix}_announcement_mixer_input", f"{prefix}_media_mixer_input"],
        )

        self.assertEqual(announcement["platform"], "resampler")
        self.assertEqual(
            announcement["output_speaker"], f"{prefix}_announcement_mixer_input"
        )
        self.assertEqual(announcement["sample_rate"], 48000)
        self.assertEqual(media["platform"], "resampler")
        self.assertEqual(media["output_speaker"], f"{prefix}_media_mixer_input")
        self.assertEqual(media["sample_rate"], 48000)

        player = config["media_player"][0]
        self.assertEqual(player["volume_initial"], "100%")
        self.assertEqual(player["buffer_size"], 192000)
        self.assertFalse(player["task_stack_in_psram"])
        self.assertEqual(
            player["announcement_pipeline"],
            {
                "speaker": f"{prefix}_announcement_resampler",
                "format": "FLAC",
                "sample_rate": 48000,
                "num_channels": 1,
            },
        )
        self.assertEqual(
            player["media_pipeline"],
            {
                "speaker": f"{prefix}_media_resampler",
                "format": "FLAC",
                "sample_rate": 48000,
                "num_channels": 1,
            },
        )

    def test_speaker_only_graph_has_distinct_music_and_announcement_inputs(
        self,
    ) -> None:
        self.assert_audio_graph("speaker-music-test.yaml", "test", "test_speaker")

    def test_production_graph_has_distinct_music_and_announcement_inputs(self) -> None:
        self.assert_audio_graph("voice-presence-s3-4mb.yaml", "va", "va_spk")

    def test_both_firmwares_use_dual_slot_esphome_ota(self) -> None:
        for filename in ("speaker-music-test.yaml", "voice-presence-s3-4mb.yaml"):
            with self.subTest(filename=filename):
                config = _load_config(filename)
                self.assertEqual(
                    config["esp32"]["partitions"], "partitions_4mb_ota.csv"
                )
                self.assertEqual(config["ota"], [{"platform": "esphome"}])

        with (ROOT / "partitions_4mb_ota.csv").open(
            encoding="utf-8", newline=""
        ) as source:
            rows = list(
                csv.reader(line for line in source if not line.lstrip().startswith("#"))
            )
        partitions = {
            row[0].strip(): [column.strip() for column in row] for row in rows
        }
        self.assertEqual(partitions["app0"][2], "ota_0")
        self.assertEqual(partitions["app1"][2], "ota_1")
        self.assertEqual(int(partitions["app0"][4], 16), 0x1E0000)
        self.assertEqual(int(partitions["app1"][4], 16), 0x1E0000)

    def test_device_firmwares_scan_wifi_without_pinning_a_roaming_bssid(self) -> None:
        for filename in (
            "speaker-music-test.yaml",
            "voice-audio-test.yaml",
            "voice-presence-s3-4mb.yaml",
        ):
            with self.subTest(filename=filename):
                wifi = _load_config(filename)["wifi"]
                self.assertFalse(wifi["fast_connect"])
                self.assertNotIn("bssid", wifi["networks"][0])

        production_wifi = _load_config("voice-presence-s3-4mb.yaml")["wifi"]
        self.assertEqual("9dB", production_wifi["output_power"])

    def test_api_client_disconnect_only_stops_wake_word_after_last_client(self) -> None:
        for filename in (
            "voice-presence-s3-4mb-sim-template.yaml",
            "voice-presence-s3-4mb.yaml",
        ):
            with self.subTest(filename=filename):
                disconnected = _load_config(filename)["api"][
                    "on_client_disconnected"
                ]
                self.assertEqual(len(disconnected), 1)
                guarded = disconnected[0]["if"]
                self.assertEqual(
                    guarded["condition"], {"not": {"api.connected": None}}
                )
                self.assertEqual(
                    guarded["then"],
                    [{"voice_assistant.stop": None}, {"micro_wake_word.stop": None}],
                )

    def test_voice_assistant_ducks_music_and_does_not_own_amplifier(self) -> None:
        config = _load_config("voice-presence-s3-4mb.yaml")
        voice = config["voice_assistant"]

        self.assertEqual(voice["media_player"], "ha_speaker")
        self.assertNotIn("speaker", voice)
        self.assertNotIn("amp_enable", repr(voice))

        start_ducking = voice["on_start"][0]["mixer_speaker.apply_ducking"]
        self.assertEqual(
            start_ducking,
            {
                "id": "va_media_mixer_input",
                "decibel_reduction": 30,
                "duration": "100ms",
            },
        )
        for event in ("on_end", "on_error"):
            restore = next(
                action["mixer_speaker.apply_ducking"]
                for action in voice[event]
                if "mixer_speaker.apply_ducking" in action
            )
            self.assertEqual(restore["id"], "va_media_mixer_input")
            self.assertEqual(restore["decibel_reduction"], 0)
            self.assertEqual(restore["duration"], "300ms")

        player = config["media_player"][0]
        self.assertIn("amp_enable", repr(player["on_play"]))
        self.assertIn("amp_enable", repr(player["on_announcement"]))
        self.assertIn("amp_enable", repr(player["on_idle"]))
        self.assertIn("amp_enable", repr(player["on_pause"]))

    def test_wake_word_has_audible_confirmation_before_assist(self) -> None:
        config = _load_config("voice-presence-s3-4mb.yaml")
        wake = config["micro_wake_word"]["on_wake_word_detected"]
        self.assertEqual(wake[0], {"script.execute": "play_wake_beep"})
        self.assertEqual(wake[1], {"script.wait": "play_wake_beep"})
        self.assertIn("voice_assistant.start", wake[2])

        beep = next(script for script in config["script"] if script["id"] == "play_wake_beep")
        self.assertEqual(beep["mode"], "single")
        self.assertEqual(config["wake_beep"]["speaker"], "va_announcement_mixer_input")
        self.assertIn("wake_beep", config["external_components"][0]["components"])
        test_button = next(
            button for button in config["button"] if button["name"] == "Test Wake Beep"
        )
        self.assertEqual(test_button["entity_category"], "diagnostic")
        self.assertEqual(
            test_button["on_press"], [{"script.execute": "play_wake_beep"}]
        )
        self.assertTrue(
            any("wake_beep_feedback).play" in action.get("lambda", "") for action in beep["then"])
        )
        self.assertFalse(any("speaker.play" in action for action in beep["then"]))

        source = (ROOT / "components" / "wake_beep" / "wake_beep.cpp").read_text()
        self.assertIn("constexpr float amplitude = 22000.0f", source)
        self.assertIn("this->write_offset_ += written", source)
        self.assertIn("this->audio_.size() - this->write_offset_", source)
        self.assertIn("Wake beep complete: wrote all %u bytes", source)

    def test_wheels_on_bus_phrase_targets_pinned_super_simple_songs_track(self) -> None:
        sentence = _load_config(
            "home-assistant/custom_sentences/en/s3_voice_music.yaml"
        )
        package = _load_config("home-assistant/packages/s3_voice_music.yaml")

        intent_name = "PlayPinnedWheelsOnBus"
        sentences = sentence["intents"][intent_name]["data"][0]["sentences"]
        self.assertEqual(sentences, ["play [the] wheels on the bus"])

        intent = package["intent_script"][intent_name]
        action = intent["action"][0]
        self.assertEqual(action["action"], "music_assistant.play_media")
        self.assertEqual(
            action["target"]["entity_id"],
            "media_player.s3_voice_presence_speaker_2",
        )
        self.assertEqual(
            action["data"],
            {
                "media_id": "simpmusic--iSLVzMSM://track/BEO86-RwjZk",
                "media_type": "track",
                "enqueue": "replace",
            },
        )
        self.assertIn("Super Simple Songs", intent["speech"]["text"])


if __name__ == "__main__":
    unittest.main()
