"""Contracts for the assembled local HAOS add-on."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import yaml

SPIKE_ROOT = Path(__file__).resolve().parents[1]
ASSEMBLER_PATH = SPIKE_ROOT / "assemble_haos_addon.py"
SPEC = importlib.util.spec_from_file_location("assemble_haos_addon", ASSEMBLER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load HAOS add-on assembler")
ASSEMBLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ASSEMBLER)


class HAOSAddonTests(unittest.TestCase):
    """Keep Supervisor packaging and provider provenance reproducible."""

    def test_config_matches_music_assistant_runtime_contract(self) -> None:
        config = yaml.safe_load((SPIKE_ROOT / "haos-addon" / "config.yaml").read_text())

        self.assertEqual(config["slug"], "simpmusic_music_assistant")
        self.assertEqual(config["version"], "2.9.13.1")
        self.assertEqual(config["arch"], ["amd64", "aarch64"])
        self.assertEqual(config["startup"], "application")
        self.assertEqual(config["boot"], "manual")
        self.assertTrue(config["homeassistant_api"])
        self.assertTrue(config["host_network"])
        self.assertTrue(config["ingress"])
        self.assertTrue(config["audio"])
        self.assertIn("media:rw", config["map"])
        self.assertNotIn("image", config)

    def test_dockerfile_pins_music_assistant_image_digest(self) -> None:
        dockerfile = (SPIKE_ROOT / "haos-addon" / "Dockerfile").read_text()

        self.assertIn("ghcr.io/music-assistant/server:2.9.13@sha256:", dockerfile)
        self.assertIn("COPY simpmusic", dockerfile)
        self.assertIn("providers' / 'simpmusic'", dockerfile)

    def test_assembly_copies_canonical_provider_and_records_digest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "simpmusic_music_assistant"
            ASSEMBLER.assemble(output)

            provider = SPIKE_ROOT / "provider" / "simpmusic"
            self.assertEqual(
                (output / "simpmusic" / "manifest.json").read_bytes(),
                (provider / "manifest.json").read_bytes(),
            )
            metadata = json.loads((output / "assembly.json").read_text())
            self.assertEqual(metadata["provider_source"], "provider/simpmusic")
            self.assertEqual(
                metadata["provider_sha256"], ASSEMBLER._tree_digest(provider)
            )

    def test_assembly_refuses_to_overwrite_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "existing"
            output.mkdir()

            with self.assertRaises(FileExistsError):
                ASSEMBLER.assemble(output)


if __name__ == "__main__":
    unittest.main()
