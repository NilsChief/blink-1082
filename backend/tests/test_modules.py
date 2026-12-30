import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.models.tables import Module, utcnow
from app.protocol.commands import Item, Picture, Text, build_program, set_clock
from app.protocol.packet import build_packet
from app.sdk import ModuleError, Web
from app.services.modules import ModuleService, SettingsProblem, current_parts, to_parts
from app.transport.simulator import SimulatedSign

FOLDER = Path(__file__).parent.parent / "modules"

WEATHER = {
    "current": {"temperature_2m": 63.7, "weather_code": 2, "wind_speed_10m": 5.2},
    "daily": {
        "temperature_2m_max": [68.4],
        "temperature_2m_min": [51.5],
        "precipitation_probability_max": [10],
    },
}
NEWS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Top stories</title>
<item><title>First &amp;amp; best - The Paper</title><source url="x">The Paper</source></item>
<item><title>Second - with a dash</title></item></channel></rss>"""


def service(answer: str = "", status: int = 200) -> ModuleService:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, text=answer))
    return ModuleService(None, FOLDER, Web(transport))


def run(key: str, answer: str = "", status: int = 200, **values):
    modules = service(answer, status)
    kind = modules.types()[0][key]
    defaults = {s.key: s.default for s in kind.settings}
    settings = modules.clean(kind, defaults | values)
    return to_parts(asyncio.run(modules._load(key)(settings, modules._web)))


def test_every_module_in_the_folder_is_valid():
    types, problems = service().types()
    assert set(types) == {"clock", "weather", "news", "json_value", "webhook"}
    assert problems == []


def test_weather():
    text = "Redondo Beach 64°F Partly cloudy  High 68° Low 52°  Rain 10%"
    assert run("weather", json.dumps(WEATHER)) == [{"type": "text", "text": text}]
    with pytest.raises(ModuleError, match="incomplete"):
        run("weather", "{}")
    with pytest.raises(ModuleError, match="error 500"):
        run("weather", "", 500)


def test_news_drops_the_source_but_keeps_other_dashes():
    assert run("news", NEWS)[0]["text"] == "NEWS: First & best  *  Second - with a dash"
    assert "The Paper" in run("news", NEWS, source=True)[0]["text"]
    with pytest.raises(ModuleError, match="not an RSS"):
        run("news", "<html><p>hello</html>")


def test_json_value():
    answer = json.dumps({"data": [{"price": 12.345}], "on": True})
    where = {"url": "http://ha.local/x", "path": "data.0.price", "before": "$", "decimals": 2}
    assert run("json_value", answer, **where)[0]["text"] == "$12.35"
    with pytest.raises(ModuleError, match="nothing at 'nope'"):
        run("json_value", answer, url="http://ha.local/x", path="data.0.nope")


def test_clock():
    assert run("clock", show="time") == [{"type": "time"}]
    assert run("clock", date_format="iso")[1]["text"].endswith(f"{datetime.now():%Y-%m-%d}")


def test_settings_are_checked_and_secrets_stay_with_their_address():
    modules = service()
    kind = modules.types()[0]["json_value"]
    saved = modules.clean(kind, {"url": "http://a/", "token": "secret"})
    assert modules.clean(kind, {"url": "http://a/", "token": ""}, saved)["token"] == "secret"
    with pytest.raises(SettingsProblem, match="again"):
        modules.clean(kind, {"url": "http://evil/", "token": ""}, saved)
    with pytest.raises(SettingsProblem, match="http"):
        modules.clean(kind, {"url": "file:///etc/passwd"})
    with pytest.raises(SettingsProblem, match="from -90 to 90"):
        modules.clean(modules.types()[0]["weather"], {"latitude": 100, "longitude": 1})


def test_long_text_is_cut_between_words():
    text = to_parts(["word " * 200])[0]["text"]
    assert len(text) <= 500 and text.endswith("word...")


def test_old_values_disappear():
    kind = service().types()[0]
    module = Module(module_key="webhook", enabled=True, settings={"values": {"minutes": 60}})
    value = {"at": (utcnow() - timedelta(minutes=30)).isoformat(), "parts": [{"type": "time"}]}
    module.last_value = value
    assert current_parts(module, kind["webhook"])
    module.last_value = value | {"minutes": 10}
    assert not current_parts(module, kind["webhook"])
    module.interval_seconds = 900
    module.last_value = value | {"at": (utcnow() - timedelta(hours=7)).isoformat()}
    assert not current_parts(module, kind["weather"])


def test_program_runs_on_the_sign_and_sends_only_changes():
    sign, heart = SimulatedSign(), Picture(2, 1, "12")

    def show(program, before=None):
        bodies = program.changes(before)
        for body in [*bodies, *set_clock(datetime(2026, 12, 30, 15, 4))]:
            sign.feed(build_packet(body))
        assert sign.status == 0x40
        return bodies

    def items(weather):
        return [
            Item([Text("HI"), heart, heart], "hold", 4),
            Item([Text(weather)] if weather else [], "rotate", 4, 1200),
            Item([Text("", time=True), heart], "hold", 3),
        ]

    first = build_program(items("64"))
    show(first)
    assert (sign.sequence, sign.clock) == ("BCD", "1504")
    assert sign.files["B"].endswith(b"HI\x14E\x14E") and sign.files["D"].endswith(b"\x13\x14E")
    second = build_program(items("65"))
    assert len(show(second, first)) == 1 and sign.files["C"].endswith(b"65")
    third = build_program(items(""))
    show(third, second)
    assert sign.sequence == "BD"
    assert third.changes(third) == []
