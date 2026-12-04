# aioepisode

Asyncio TCP JSON client for **Episode EA-RSP** multi-zone amplifiers (verified on EA-RSP-8D-100; topology supports 2D/8D/12D/16D).

Home Assistant talks to the amp only through this library (`episode_rsp` integration). The integration lists a **pinned PyPI** version in its `manifest.json` `requirements`.

## Install

```bash
pip install aioepisode==0.1.0
```

Development (from this tree):

```bash
uv pip install -e .
uv run pytest tests -q
```

## Publish

Releases are tagged (`v0.1.0`) and published to PyPI from GitHub Actions (trusted publishing). Do not cut a public release until live hardware validation is complete, unless you are intentionally publishing an early packaging surface.

## Protocol notes

- Default port `8080`
- Send JSON + LF; receive brace-balanced bare JSON
- Login required on every socket; status `402` triggers re-login
- Status `403`: change the default web UI password
- Status `701`: amplifier is in Voltage Trigger mode
- Zone/input counts come from GET indexed arrays; model SKU is inferred (or forced by the integration)
