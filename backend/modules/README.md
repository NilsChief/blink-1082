# Modules

Each module is one folder with two files:

- `module.json` describes the module and its settings. The admin panel builds the settings form from it.
- `module.py` holds one Python class that returns the text to show.

Planned `module.json` format:

```json
{
  "key": "weather",
  "name": "Weather",
  "version": "1.0.0",
  "default_interval_seconds": 900,
  "settings": [
    { "key": "latitude", "label": "Latitude", "type": "number", "required": true },
    { "key": "units", "label": "Units", "type": "choice", "options": ["fahrenheit", "celsius"] }
  ]
}
```

The modules themselves arrive with Feature 3.
