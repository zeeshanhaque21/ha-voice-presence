"""Configure an ESPHome media player as a Music Assistant playback target."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
from collections.abc import Sequence
from typing import Any, Self

import aiohttp
from music_assistant_client import MusicAssistantClient


class SSHIngressRelay:
    """Relay local TCP connections into the HAOS add-on network over SSH."""

    def __init__(self, ssh_target: str, ingress_host: str, ingress_port: int) -> None:
        self.ssh_target = ssh_target
        self.ingress_host = ingress_host
        self.ingress_port = ingress_port
        self.server: asyncio.Server | None = None
        self.tasks: set[asyncio.Task[None]] = set()

    async def __aenter__(self) -> Self:
        self.server = await asyncio.start_server(self._accept, "127.0.0.1", 0)
        return self

    async def __aexit__(self, *_args: object) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

    @property
    def url(self) -> str:
        """Return the local HTTP URL for the active relay."""
        if self.server is None or not self.server.sockets:
            raise RuntimeError("SSH ingress relay is not running")
        port = self.server.sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}"

    def _accept(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.create_task(self._relay(reader, writer))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _relay(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        process = await asyncio.create_subprocess_exec(
            "ssh",
            self.ssh_target,
            "nc",
            self.ingress_host,
            str(self.ingress_port),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        if process.stdin is None or process.stdout is None:
            raise RuntimeError("Unable to open the SSH ingress relay streams")

        async def copy(
            source: asyncio.StreamReader, destination: asyncio.StreamWriter
        ) -> None:
            while data := await source.read(64 * 1024):
                destination.write(data)
                await destination.drain()
            with contextlib.suppress(ConnectionError):
                destination.write_eof()

        try:
            await asyncio.gather(
                copy(reader, process.stdin),
                copy(process.stdout, writer),
            )
            return_code = await process.wait()
            if return_code != 0:
                stderr = b""
                if process.stderr is not None:
                    stderr = await process.stderr.read()
                detail = stderr.decode(errors="replace").strip()
                raise RuntimeError(f"SSH ingress relay failed: {detail or return_code}")
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()


async def websocket_command(
    websocket: aiohttp.ClientWebSocketResponse,
    message_id: int,
    command_type: str,
    **kwargs: object,
) -> Any:
    """Send one Home Assistant WebSocket command and require success."""
    await websocket.send_json({"id": message_id, "type": command_type, **kwargs})
    response = await websocket.receive_json()
    if not response.get("success"):
        raise RuntimeError(f"Home Assistant command {command_type} failed: {response}")
    return response["result"]


async def get_hass_user(ha_url: str, token: str) -> dict[str, Any]:
    """Authenticate the supplied token and return its Home Assistant user."""
    websocket_url = ha_url.replace("http://", "ws://", 1).replace(
        "https://", "wss://", 1
    )
    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"{websocket_url}/api/websocket") as websocket,
    ):
        required = await websocket.receive_json()
        if required.get("type") != "auth_required":
            raise RuntimeError("Unexpected Home Assistant authentication handshake")
        await websocket.send_json({"type": "auth", "access_token": token})
        authenticated = await websocket.receive_json()
        if authenticated.get("type") != "auth_ok":
            raise RuntimeError("HASS_TOKEN was rejected by Home Assistant")
        return await websocket_command(websocket, 1, "auth/current_user")


async def configure_hass_internal_url(
    ha_url: str, token: str, internal_url: str
) -> bool:
    """Make device-facing media URLs use a LAN-reachable Home Assistant URL."""
    ha_url = ha_url.rstrip("/")
    internal_url = internal_url.rstrip("/")
    headers = {"Authorization": f"Bearer {token}"}
    websocket_url = ha_url.replace("http://", "ws://", 1).replace(
        "https://", "wss://", 1
    )

    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.get(f"{ha_url}/api/config") as response:
            response.raise_for_status()
            current = await response.json()
        if current.get("internal_url") == internal_url:
            return False

        async with session.ws_connect(f"{websocket_url}/api/websocket") as websocket:
            required = await websocket.receive_json()
            if required.get("type") != "auth_required":
                raise RuntimeError("Unexpected Home Assistant authentication handshake")
            await websocket.send_json({"type": "auth", "access_token": token})
            authenticated = await websocket.receive_json()
            if authenticated.get("type") != "auth_ok":
                raise RuntimeError("HASS_TOKEN was rejected by Home Assistant")
            await websocket_command(
                websocket,
                1,
                "config/core/update",
                internal_url=internal_url,
            )

        async with session.get(f"{ha_url}/api/config") as response:
            response.raise_for_status()
            updated = await response.json()
        if updated.get("internal_url") != internal_url:
            raise RuntimeError("Home Assistant did not persist the internal URL")
        return True


def merge_player_ids(configured: Sequence[str], target: str) -> list[str]:
    """Return stable, de-duplicated player IDs containing the target."""
    return list(dict.fromkeys([*configured, target]))


async def configure_music_assistant(
    relay_url: str,
    user: dict[str, Any],
    player_entity_id: str,
) -> tuple[str, bool]:
    """Create or update the Home Assistant player provider."""
    headers = {
        "X-Remote-User-ID": user["id"],
        "X-Remote-User-Name": user["name"],
        "X-Remote-User-Display-Name": user["name"],
    }
    async with aiohttp.ClientSession(headers=headers) as ingress_session:
        client = MusicAssistantClient(relay_url, ingress_session, token=None)
        listener: asyncio.Task[None] | None = None
        try:
            # The ingress server authenticates the HA user from headers. The client
            # library still demands an MA token, so establish the authenticated
            # transport before start_listening calls its token gate.
            await client.connection.connect()
            ready = asyncio.Event()
            listener = asyncio.create_task(client.start_listening(ready))
            await asyncio.wait_for(ready.wait(), timeout=30)

            providers = [
                provider
                for provider in client.providers
                if provider.domain == "hass_players"
            ]
            if len(providers) > 1:
                raise RuntimeError(
                    "Multiple hass_players providers require manual cleanup"
                )

            changed = False
            if providers:
                provider = providers[0]
                config = await client.config.get_provider_config(provider.instance_id)
                configured = config.get_value("players") or []
                player_ids = merge_player_ids(configured, player_entity_id)
                if player_ids != list(configured):
                    await client.config.save_provider_config(
                        "hass_players",
                        {
                            "log_level": config.get_value("log_level") or "GLOBAL",
                            "players": player_ids,
                        },
                        instance_id=provider.instance_id,
                    )
                    changed = True
                instance_id = provider.instance_id
            else:
                entries = await client.config.get_provider_config_entries(
                    "hass_players"
                )
                player_entry = next(
                    entry for entry in entries if entry.key == "players"
                )
                eligible = {option.value for option in player_entry.options or []}
                if player_entity_id not in eligible:
                    raise RuntimeError(
                        f"{player_entity_id} is not eligible for Music Assistant import"
                    )
                config = await client.config.save_provider_config(
                    "hass_players",
                    {"log_level": "GLOBAL", "players": [player_entity_id]},
                )
                instance_id = config.instance_id
                changed = True

            for _attempt in range(30):
                player = next(
                    (
                        candidate
                        for candidate in client.players
                        if candidate.player_id == player_entity_id
                    ),
                    None,
                )
                if player is not None and player.available:
                    return instance_id, changed
                await asyncio.sleep(1)
            raise RuntimeError("Music Assistant did not register the ESPHome player")
        finally:
            if listener is not None:
                listener.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await listener
            await client.disconnect()


async def align_wrapper_area(
    ha_url: str,
    token: str,
    player_entity_id: str,
) -> tuple[str, str, bool]:
    """Put the Music Assistant wrapper device in the source player's area."""
    websocket_url = ha_url.replace("http://", "ws://", 1).replace(
        "https://", "wss://", 1
    )
    for _attempt in range(30):
        async with (
            aiohttp.ClientSession() as session,
            session.ws_connect(f"{websocket_url}/api/websocket") as websocket,
        ):
            await websocket.receive_json()
            await websocket.send_json({"type": "auth", "access_token": token})
            if (await websocket.receive_json()).get("type") != "auth_ok":
                raise RuntimeError("HASS_TOKEN was rejected by Home Assistant")
            entities = await websocket_command(
                websocket, 1, "config/entity_registry/list"
            )
            source = next(
                (entry for entry in entities if entry["entity_id"] == player_entity_id),
                None,
            )
            wrapper = next(
                (
                    entry
                    for entry in entities
                    if entry["platform"] == "music_assistant"
                    and entry.get("unique_id") == player_entity_id
                ),
                None,
            )
            if source is None:
                raise RuntimeError(
                    f"Home Assistant entity not found: {player_entity_id}"
                )
            if wrapper is None:
                await asyncio.sleep(1)
                continue

            devices = await websocket_command(
                websocket, 2, "config/device_registry/list"
            )
            by_device_id = {entry["id"]: entry for entry in devices}
            source_device = by_device_id[source["device_id"]]
            wrapper_device = by_device_id[wrapper["device_id"]]
            area_id = source_device.get("area_id")
            if not area_id:
                raise RuntimeError(
                    "The ESPHome player device needs an area for Assist routing"
                )
            changed = wrapper_device.get("area_id") != area_id
            if changed:
                await websocket_command(
                    websocket,
                    3,
                    "config/device_registry/update",
                    device_id=wrapper["device_id"],
                    area_id=area_id,
                )
            return wrapper["entity_id"], area_id, changed
    raise RuntimeError(
        "Home Assistant did not create the Music Assistant wrapper entity"
    )


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ha-url", required=True)
    parser.add_argument("--ha-internal-url", required=True)
    parser.add_argument("--haos-ssh", required=True)
    parser.add_argument("--ingress-host", required=True)
    parser.add_argument("--ingress-port", type=int, default=8094)
    parser.add_argument("--player-entity", required=True)
    return parser.parse_args()


async def async_main(args: argparse.Namespace) -> None:
    """Configure the player provider and Home Assistant area mapping."""
    token = os.environ.get("HASS_TOKEN")
    if not token:
        raise RuntimeError("HASS_TOKEN is required")
    user = await get_hass_user(args.ha_url, token)
    if not user.get("is_owner") or not user.get("is_admin"):
        raise RuntimeError("HASS_TOKEN must belong to a Home Assistant owner/admin")
    internal_url_changed = await configure_hass_internal_url(
        args.ha_url, token, args.ha_internal_url
    )

    async with SSHIngressRelay(
        args.haos_ssh, args.ingress_host, args.ingress_port
    ) as relay:
        instance_id, provider_changed = await configure_music_assistant(
            relay.url, user, args.player_entity
        )
    wrapper_entity, area_id, area_changed = await align_wrapper_area(
        args.ha_url, token, args.player_entity
    )
    print(
        json.dumps(
            {
                "provider_instance": instance_id,
                "provider_changed": provider_changed,
                "player_entity": args.player_entity,
                "wrapper_entity": wrapper_entity,
                "area_id": area_id,
                "area_changed": area_changed,
                "internal_url": args.ha_internal_url.rstrip("/"),
                "internal_url_changed": internal_url_changed,
            },
            indent=2,
        )
    )


def main() -> None:
    """Run the configuration command."""
    asyncio.run(async_main(parse_args()))


if __name__ == "__main__":
    main()
