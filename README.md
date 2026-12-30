# Blink-1082

A web app for managing BetaBrite LED signs on your own network: messages, pictures, effects, live data modules, alerts and a preview.

**Status: Feature 2.** You can add signs, test the connection, write messages that mix fonts, colors, widths and pictures, choose any of the sign's effects, draw or upload pictures, preview everything, and see every update in a log. The Admin page manages the app's look and database. Modules, alerts and schedules come next.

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
