from app.sdk import ModuleError

URL = "https://api.open-meteo.com/v1/forecast"

# World Meteorological Organization weather codes, as listed by Open-Meteo.
WEATHER = {
    0: "Clear",
    1: "Mostly clear",
    2: "Partly cloudy",
    3: "Cloudy",
    45: "Fog",
    48: "Freezing fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    56: "Freezing drizzle",
    57: "Freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Light showers",
    81: "Showers",
    82: "Heavy showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm, hail",
    97: "Heavy thunderstorm",
    99: "Thunderstorm, hail",
}


async def update(settings, web):
    fahrenheit = settings["units"] == "fahrenheit"
    data = await web.get_json(
        URL,
        {
            "latitude": settings["latitude"],
            "longitude": settings["longitude"],
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "temperature_unit": "fahrenheit" if fahrenheit else "celsius",
            "wind_speed_unit": "mph" if fahrenheit else "kmh",
            "timezone": "auto",
            "forecast_days": 1,
        },
    )
    try:
        now, today = data["current"], data["daily"]
        unit = "°F" if fahrenheit else "°C"
        text = (
            f"{round(now['temperature_2m'])}{unit} {WEATHER.get(now['weather_code'], '')}".strip()
        )
        if settings["wind"]:
            text += f", wind {round(now['wind_speed_10m'])} {'mph' if fahrenheit else 'km/h'}"
        if settings["forecast"]:
            high, low = today["temperature_2m_max"][0], today["temperature_2m_min"][0]
            text += f"  High {round(high)}° Low {round(low)}°"
            # Not every weather model gives a chance of rain.
            if (rain := today["precipitation_probability_max"][0]) is not None:
                text += f"  Rain {round(rain)}%"
    except (KeyError, IndexError, TypeError) as err:
        raise ModuleError("The weather service sent an incomplete answer.") from err
    return [f"{settings['place']} {text}".strip()]
