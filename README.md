# Blink-1082

A web app for managing BetaBrite LED signs on your own network: messages, pictures, effects, live data modules, alerts and a preview.

**Status: Feature 4.** You can add signs, write messages with any of the sign's fonts, colors and effects, draw or upload pictures, and preview everything. Modules bring in the clock, weather, news, any JSON value and text from Home Assistant. Playlists show messages and modules in turn and keep them up to date. Alerts take over the sign and end by themselves. Schedules start playlists, keep the sign dark at night and set its clock.

## Layout

| Folder | Contents |
| --- | --- |
| `database/` | SQL to create the database, and later upgrades in `migrations/` |
| `backend/app/` | Python app (FastAPI) |
| `backend/modules/` | Plug-in modules, one folder each |
| `frontend/` | Web pages (React, Tailwind) |
| `data/` | Settings saved by the app; not in Git |
| `docs/` | Setup notes |

Start with [docs/setup.md](docs/setup.md).

## Development

```
cd backend && pip install -r requirements-dev.txt && python -m pytest && ruff check .
cd frontend && npm ci && npm run build
```

To try the app without a sign, add a sign with the connection "Simulator". To test over the network, run a stand-in sign with `python -m app.transport.simulator --port 10001` in `backend/`.
