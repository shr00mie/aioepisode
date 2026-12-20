# aioepisode

Asyncio websocket JSON client for **Episode EA-RSP** multi-zone amplifiers (2D / 8D / 12D / 16D).

Used by the [Episode Amplifier](https://github.com/shr00mie/episode_rsp) Home Assistant integration.

## Install

```bash
pip install aioepisode
```

## Quick start

```python
import asyncio
from aioepisode import EpisodeClient

async def main() -> None:
    client = EpisodeClient("192.168.1.50", 8080, "admin", "secret")
    await client.async_connect()
    try:
        state = await client.async_poll()
        print(state.name, "power_on=", state.power_on)
        for zone in state.zones:
            print(zone.index, zone.name, zone.volume, zone.muted)
    finally:
        await client.async_disconnect()

asyncio.run(main())
```

## Protocol

The client uses the websocket API of the amplifier's web interface, `ws://<host>/ws`. See [PROTOCOL.md](PROTOCOL.md) for why this replaced the TCP JSON API on port 8080.

- A configured port of `8080` connects to the websocket on port 80. Any other configured port is used as the websocket port, including `3000`.
- One `configure` request reads the full amplifier state, including the turn-on volume and the reported model.
- Writes use `configure` with `changed_item`, and the amplifier returns the updated state.
- The client logs in with the configured credentials and logs in again after status `402`, `405`, or `408`.
- Disconnecting closes the websocket without sending `logout`, because websocket login is shared with the web interface.
- Status `403`: change the default web UI password first.
- Status `200` means the amplifier is on. Status `700`, `701`, and `702` mean standby.
- Requires `websockets>=15`.

## Development

```bash
uv pip install -e .
uv run pytest tests -q
```

## Contributing

Please read [CONTRIBUTING.md](CONTRIBUTING.md). Open a templated issue before non-trivial pull requests.

## Security

See [SECURITY.md](SECURITY.md) for private vulnerability reporting. Do not post passwords in public issues.

## License

MIT
