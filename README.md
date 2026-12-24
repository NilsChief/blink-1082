# Blink-1082

A web app for managing BetaBrite LED signs on your own network: messages, pictures, effects, live data modules, alerts and a preview.

**Status: scaffold.** This repository has the folders, configuration files and database only. The app does not start yet. That comes with Feature 1.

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
