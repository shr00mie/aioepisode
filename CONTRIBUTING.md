# Contributing to aioepisode

Thanks for helping improve the Episode EA-RSP protocol library.

## Issues first

1. Search [existing issues](https://github.com/shr00mie/aioepisode/issues) (open and closed).
2. Open an issue with the **Bug report** or **Feature request** template before non-trivial code changes.
3. Keep “how do I…?” usage questions on the [Home Assistant Community](https://community.home-assistant.io/) unless they reveal a library bug.

## Pull requests

Pull requests are welcome after an issue is agreed (docs/typo fixes can skip that).

- Link the related issue.
- Keep changes focused; match existing style and typing.
- Add or update tests under `tests/` when behavior changes.
- Do not commit credentials, `.env` files, or live amp dumps that contain secrets.
- Run tests locally: `uv run pytest tests -q` (or the equivalent documented in the README).

Development for the broader Episode Amplifier project (Home Assistant integration and dashboard card) happens in a private monorepo. Public PRs here are reviewed and ported by the maintainer.

## Scope

This repository is the async TCP JSON client only. Integration and Lovelace card bugs belong in:

- [episode_rsp](https://github.com/shr00mie/episode_rsp)
- [episode-amp-card](https://github.com/shr00mie/episode-amp-card)
