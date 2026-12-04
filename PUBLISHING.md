# Publishing aioepisode to PyPI

CI is ready (`.github/workflows/publish.yml` + GitHub Environment `pypi`). The first upload needs a **pending trusted publisher** on your PyPI account:

1. Sign in at [pypi.org](https://pypi.org/)
2. Open [Publishing](https://pypi.org/manage/account/publishing/)
3. Under **pending publisher**, add:
   - **PyPI Project Name:** `aioepisode`
   - **Owner:** `shr00mie`
   - **Repository name:** `aioepisode`
   - **Workflow name:** `publish.yml`
   - **Environment name:** `pypi`
4. Re-run the failed publish workflow (or publish a new GitHub Release / `workflow_dispatch`)

Until that succeeds, the Marketplace integration can pin:

```text
aioepisode @ git+https://github.com/shr00mie/aioepisode.git@v0.1.0
```

via `AIOEPISODE_SOURCE=git ./scripts/sync-marketplace.sh` in the monorepo.
