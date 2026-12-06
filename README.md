# aioepisode

Asyncio TCP JSON client for **Episode EA-RSP** multi-zone amplifiers (2D / 8D / 12D / 16D).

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

- Default TCP port `8080`
- UTF-8 JSON frames (send JSON + LF; receive brace-balanced JSON)
- Login required on every socket; status `402` triggers re-login
- Status `403`: change the default web UI password first
- Status `701`: amplifier is in Voltage Trigger mode
- Zone and input counts come from GET indexed arrays; model SKU is inferred by the caller when needed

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
