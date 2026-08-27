"""Structural contracts for the Task CLI deployment interface."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class DeploymentTaskfileTests(unittest.TestCase):
    """Keep deployment commands safe and reproducible."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.taskfile = yaml.safe_load((ROOT / "Taskfile.yml").read_text())
        cls.tasks = cls.taskfile["tasks"]
        cls.configure_player = (
            ROOT / "spikes" / "simpmusic-ma-provider" / "configure_hass_player.py"
        ).read_text()

    def test_expected_deployment_tasks_are_available(self) -> None:
        self.assertEqual(
            {
                "esp32:compile",
                "esp32:flash-usb",
                "esp32:ota",
                "ha:voice:deploy",
                "simpmusic:bridge:build",
                "simpmusic:bridge:deploy",
                "simpmusic:bridge:verify",
                "simpmusic:nfs:harden",
                "simpmusic:nfs:verify",
                "simpmusic:nfs:restart",
                "simpmusic:addon:deploy",
                "simpmusic:addon:activate",
                "simpmusic:addon:restart",
                "simpmusic:player:configure",
                "simpmusic:addon:rollback",
                "simpmusic:deploy",
                "simpmusic:status",
            },
            set(self.tasks),
        )

    def test_esp32_deployments_use_explicit_usb_and_ota_targets(self) -> None:
        usb = repr(self.tasks["esp32:flash-usb"])
        ota = repr(self.tasks["esp32:ota"])

        self.assertIn("ESP32_USB_PORT", usb)
        self.assertIn("ESP32_HOST", ota)
        self.assertIn("esphome upload", usb)
        self.assertIn("esphome upload", ota)

    def test_default_deploy_does_not_activate_custom_addon(self) -> None:
        commands = self.tasks["simpmusic:deploy"]["cmds"]

        self.assertNotIn(
            {"task": "simpmusic:addon:activate"},
            commands,
        )
        self.assertIn({"task": "simpmusic:addon:deploy"}, commands)

    def test_addon_install_requires_manual_boot_and_active_nas_mount(self) -> None:
        task = self.tasks["simpmusic:addon:deploy"]
        rendered = repr(task)

        self.assertIn("/media/simpmusic_cache", rendered)
        self.assertIn("{{.PYTHON}}", rendered)
        self.assertIn('sed -n "s/^state: //p"', rendered)
        self.assertIn('[ "$state" = "unknown" ]', rendered)
        self.assertIn("boot: manual", rendered)
        self.assertIn("state: stopped", rendered)

    def test_bridge_secret_matches_non_root_container_user(self) -> None:
        rendered = repr(self.tasks["simpmusic:bridge:deploy"])

        self.assertIn("chown 10001:10001", rendered)
        self.assertIn("chmod 0400", rendered)
        self.assertIn("SIMPMUSIC_BRIDGE_BIND_ADDRESS", rendered)

    def test_bridge_verification_waits_for_service_readiness(self) -> None:
        rendered = repr(self.tasks["simpmusic:bridge:verify"])

        self.assertIn("--retry-connrefused", rendered)
        self.assertIn("--retry 15", rendered)
        self.assertIn("http://{{.NAS_ADDRESS}}:8098/v1/health", rendered)
        self.assertNotIn("http://127.0.0.1:8098/v1/health", rendered)

    def test_nfs_hardening_is_persistent_and_ordered_after_zfs(self) -> None:
        rendered = repr(self.tasks["simpmusic:nfs:harden"])

        self.assertIn("nfs-server.service.d/simpmusic-cache.conf", rendered)
        self.assertIn("nfs.conf.d/zz-simpmusic-cache.conf", rendered)
        self.assertIn("systemctl daemon-reload", rendered)
        self.assertIn("systemctl enable nfs-server", rendered)

        override = (
            ROOT / "spikes/simpmusic-ma-provider/deploy/nfs/nfs-server-simpmusic.conf"
        ).read_text()
        self.assertIn("After=zfs-mount.service zfs.target", override)
        self.assertIn("RequiresMountsFor=/tank/simpmusic-cache", override)
        self.assertIn("Restart=on-failure", override)

        worker_config = (
            ROOT / "spikes/simpmusic-ma-provider/deploy/nfs/zz-simpmusic-cache.conf"
        ).read_text()
        self.assertIn("threads=2", worker_config)

    def test_nfs_restart_refuses_active_partial_downloads(self) -> None:
        rendered = repr(self.tasks["simpmusic:nfs:restart"])

        self.assertIn('name "*.part"', rendered)
        self.assertIn("systemctl restart nfs-server", rendered)
        self.assertIn("simpmusic:nfs:verify", rendered)

    def test_activation_rolls_back_when_custom_start_fails(self) -> None:
        task = self.tasks["simpmusic:addon:activate"]
        rendered = repr(task)

        self.assertIn('test "$custom_state" != "unknown"', rendered)
        self.assertNotIn("state: stopped", repr(task["preconditions"]))
        self.assertIn("ha apps stop {{.OFFICIAL_ADDON}}", rendered)
        self.assertIn("ha apps start {{.OFFICIAL_ADDON}}", rendered)
        self.assertIn("http://supervisor/addons/$slug/options", rendered)
        self.assertIn("set_boot {{.CUSTOM_ADDON}} auto", rendered)
        self.assertIn("set_boot {{.OFFICIAL_ADDON}} manual", rendered)
        self.assertIn("set_boot {{.CUSTOM_ADDON}} manual", rendered)
        self.assertIn("set_boot {{.OFFICIAL_ADDON}} auto", rendered)
        self.assertIn("trap rollback EXIT", rendered)
        self.assertIn("trap - EXIT", rendered)
        self.assertIn("http://{{.HAOS_ADDRESS}}:8095/info", rendered)
        self.assertNotIn("http://127.0.0.1:8095/info", rendered)
        self.assertIn("attempt_count", rendered)
        self.assertIn("exit 1", rendered)

    def test_addon_restart_refuses_active_partial_downloads(self) -> None:
        restart = repr(self.tasks["simpmusic:addon:restart"])

        self.assertIn('name "*.part"', restart)
        self.assertIn("ha apps restart {{.CUSTOM_ADDON}}", restart)
        self.assertIn("http://{{.HAOS_ADDRESS}}:8095/info", restart)
        self.assertIn("attempt_count", restart)

    def test_player_configuration_uses_hass_owner_ingress_without_browser(self) -> None:
        rendered = repr(self.tasks["simpmusic:player:configure"])

        self.assertIn("bws secret list", rendered)
        self.assertIn('select(.key == "HASS_TOKEN")', rendered)
        self.assertIn("configure_hass_player.py", rendered)
        self.assertIn("--ha-internal-url", rendered)
        self.assertIn("MA_INGRESS_HOST", rendered)
        self.assertIn("HASS_PLAYER_ENTITY", rendered)
        self.assertIn('grep -q "^state: running$"', rendered)
        self.assertIn("Home Assistant Core did not reach running state", rendered)
        self.assertNotIn("MASS_TOKEN", rendered)
        self.assertIn('"config/core/update"', self.configure_player)
        self.assertIn(
            'current.get("internal_url") == internal_url', self.configure_player
        )
        self.assertIn("Home Assistant did not persist", self.configure_player)

    def test_voice_music_deployment_is_scoped_and_checked_before_restart(self) -> None:
        task = self.tasks["ha:voice:deploy"]
        command = task["cmds"][0]["cmd"]
        rendered = repr(task)

        self.assertEqual(
            self.taskfile["vars"]["VOICE_MUSIC_SENTENCE"],
            "home-assistant/custom_sentences/en/s3_voice_music.yaml",
        )
        self.assertEqual(
            self.taskfile["vars"]["VOICE_MUSIC_PACKAGE"],
            "home-assistant/packages/s3_voice_music.yaml",
        )
        self.assertIn("/config/custom_sentences/en/s3_voice_music.yaml", rendered)
        self.assertIn("/config/packages/s3_voice_music.yaml", rendered)
        self.assertIn(
            "s3_voice_music: !include packages/s3_voice_music.yaml", rendered
        )
        self.assertIn(".configuration.yaml.s3_voice_music.bak", rendered)
        self.assertIn('cp -p "$backup" "$config"', rendered)
        self.assertIn("Restored configuration.yaml", rendered)
        self.assertIn("ha core check", rendered)
        self.assertLess(rendered.index("ha core check"), rendered.index("ha core restart"))
        self.assertIn("media_player/media_stop", rendered)
        self.assertIn('player_state\" = \"playing', rendered)
        self.assertIn('grep -q "^state: running$"', rendered)
        syntax = subprocess.run(
            ["sh", "-n"],
            input=command,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

    def test_rollback_waits_for_official_server_readiness(self) -> None:
        rendered = repr(self.tasks["simpmusic:addon:rollback"])

        self.assertIn("ha apps stop {{.CUSTOM_ADDON}}", rendered)
        self.assertIn("ha apps start {{.OFFICIAL_ADDON}}", rendered)
        self.assertIn("http://supervisor/addons/$slug/options", rendered)
        self.assertIn("set_boot {{.CUSTOM_ADDON}} manual", rendered)
        self.assertIn("set_boot {{.OFFICIAL_ADDON}} auto", rendered)
        self.assertIn("http://{{.HAOS_ADDRESS}}:8095/info", rendered)
        self.assertNotIn("http://127.0.0.1:8095/info", rendered)
        self.assertIn("attempt_count", rendered)

    def test_status_includes_nested_cached_track_files(self) -> None:
        rendered = repr(self.tasks["simpmusic:status"])

        self.assertIn("/tank/simpmusic-cache", rendered)
        self.assertIn("-maxdepth 6", rendered)


if __name__ == "__main__":
    unittest.main()
