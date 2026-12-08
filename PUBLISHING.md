# Publishing aioepisode (maintainer notes)

## GitHub Actions (preferred)

Publishing uses PyPI **Trusted Publisher** (OIDC). No long-lived PyPI API token is stored in GitHub secrets.

Configured trust (must match exactly):

| Field | Value |
| --- | --- |
| Owner | `shr00mie` |
| Repository | `aioepisode` |
| Workflow | `publish.yml` |
| Environment | `pypi` |

PyPI settings: [Trusted Publisher Management](https://pypi.org/manage/project/aioepisode/settings/publishing/).

GitHub hardening on the `pypi` environment:

- Custom deployment rules limited to tag pattern `v*` and branch `main` (for `workflow_dispatch`).

### Release steps

1. Align `pyproject.toml` version with the release tag (`vX.Y.Z`).
2. Create and publish a GitHub Release for that tag (or run **Publish to PyPI** via `workflow_dispatch` from `main`).
3. Confirm the package on [PyPI](https://pypi.org/project/aioepisode/).

## Local publish (emergency only)

Prefer Trusted Publishing. Use a short-lived project-scoped PyPI token only if CI is unavailable; never commit tokens.

```bash
cd aioepisode
uv build && UV_PUBLISH_TOKEN=… uv publish
```
