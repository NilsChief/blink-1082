from datetime import datetime

from app.sdk import Time

FORMATS = {
    "long": "%a %b {day}",
    "us": "%m/%d/%y",
    "day_first": "{day} %b %Y",
    "iso": "%Y-%m-%d",
}


async def update(settings, web):
    now = datetime.now()
    date = now.strftime(FORMATS[settings["date_format"]].format(day=now.day))
    return {"both": [Time(), "  " + date], "time": [Time()], "date": [date]}[settings["show"]]
