# Rasad workflow worker

Python worker for the `rasad-publish` workflow (Mistral Workflows SDK v4).

## Configuration (environment variables)

| Variable | Meaning | Default |
| --- | --- | --- |
| `RASAD_WORDPRESS_URL` | WordPress site base URL | required |
| `RASAD_WORDPRESS_TOKEN` | Token set in WordPress **Settings → Rasad** | required |
| `RASAD_POST_STATUS` | Requested status: `draft` or `publish` | `draft` |

On a managed deployment these come from workspace secrets bound to the deployment.
For local development copy `.env.example` to `.env` and fill in the values; a local
worker run also needs `MISTRAL_API_KEY` in the environment.

## Workflow input

`rasad-publish` accepts one JSON object:

```json
{
  "max_per_site": 3,
  "max_total": 25,
  "dry_run": false
}
```

- `max_per_site`: maximum new articles per source per run (default 3).
- `max_total`: global safety cap on translations per run (default 25).
- `dry_run`: fetch, dedupe and translate without publishing anything.

The run report returns counts (`sources`, `fetched`, `existing`, `translated`,
`published`) and a list of per-source errors.

## Development

```bash
uv sync
uv run pytest          # unit tests, no network needed
```

## Deploy (managed deployment from GitHub)

The deployment is built from this repository with:

- `build_directory`: `workflow`
- `dockerfile_path`: `Dockerfile`

Example API call:

```bash
curl -X POST https://api.mistral.ai/v1/workflows/deployments \
  -H "Authorization: Bearer $MISTRAL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "rasad-worker",
    "spec": {
      "repository_url": "https://github.com/jahanemoaser-ctrl/rasad",
      "revision": "main",
      "build_directory": "workflow",
      "dockerfile_path": "Dockerfile"
    }
  }'
```

Then bind the workspace secrets `RASAD_WORDPRESS_URL`, `RASAD_WORDPRESS_TOKEN`
and `RASAD_POST_STATUS` to the deployment, and create an hourly schedule
(cron `0 * * * *`) for `rasad-publish`.
