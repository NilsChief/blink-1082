# Modules

Each module is one folder with two files. The folder's name is the module's key.

- `module.json` describes the module and its settings. The Modules page builds the settings form from it.
- `module.py` gets the text to show.

To add a module, copy its folder here and choose "Look for new modules" on the Modules page. After you change a module's Python code, restart the app with `docker compose restart`.

Modules run with the app's full rights, so only add ones you trust.

## module.json

```json
{
  "name": "Tide",
  "description": "Shown on the Modules page.",
  "version": "1.0.0",
  "default_interval_seconds": 900,
  "min_interval_seconds": 300,
  "settings": [
    { "key": "station", "label": "Station", "type": "text", "required": true, "default": "9410660" },
    { "key": "units", "label": "Units", "type": "choice", "options": { "ft": "Feet", "m": "Meters" }, "default": "ft" }
  ],
  "style": { "color": "green", "effect": "rotate", "speed": 4 }
}
```

Setting types are `text`, `url`, `number` (with `min` and `max`), `choice`, `yes_no` and `secret`. A secret is never sent back to the web page. With `"push": true`, the module waits for text sent to `/api/webhook/ID` instead of fetching it.

## module.py

```python
from app.sdk import ModuleError


async def update(settings, web):
    data = await web.get_json("https://example.com/tide", {"station": settings["station"]})
    if "height" not in data:
        raise ModuleError("The tide service sent no height.")
    return [f"Tide {data['height']} {settings['units']}"]
```

- `web.get(url, params, headers)` returns bytes, and `web.get_json(...)` returns parsed JSON. Both have a time and size limit.
- Return a list of texts. Add `Time()` from `app.sdk` for the sign's own running clock.
- Raise `ModuleError` to show a plain explanation on the Modules page. The last good value stays on the sign for up to 6 hours.
