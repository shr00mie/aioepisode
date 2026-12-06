# Publishing aioepisode (maintainer notes)

## GitHub Actions (preferred)

Publishing uses PyPI **Trusted Publisher** (OIDC) via the `pypi` environment in `.github/workflows/publish.yml`. No API token is required in GitHub secrets when the trusted publisher is configured on PyPI for this repository.

1. Align `pyproject.toml` version with the release tag (`vX.Y.Z`).
2. Create and publish a GitHub Release for that tag (or run the workflow manually).
3. Confirm the package on [PyPI](https://pypi.org/project/aioepisode/).

## Local publish (emergency)

```bash
cd aioepisode
# Prefer a short-lived PyPI token in the environment; never commit tokens.
uv build && UV_PUBLISH_TOKEN=… uv publish
```
