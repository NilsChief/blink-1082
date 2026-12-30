from html import unescape
from xml.etree import ElementTree

from app.sdk import ModuleError

ATOM = "{http://www.w3.org/2005/Atom}"


async def update(settings, web):
    try:
        feed = ElementTree.fromstring(await web.get(settings["url"]))
    except ElementTree.ParseError as err:
        raise ModuleError("That address is not an RSS or Atom feed.") from err
    headlines = []
    for item in [*feed.iter("item"), *feed.iter(f"{ATOM}entry")]:
        title = item.findtext("title") or item.findtext(f"{ATOM}title") or ""
        title = " ".join(unescape(title).split())
        # Google News adds the source to the end of each title.
        source = (item.findtext("source") or "").strip()
        if source and not settings["source"]:
            title = title.removesuffix(f" - {source}")
        if title:
            headlines.append(title)
        if len(headlines) == settings["count"]:
            break
    if not headlines:
        raise ModuleError("The feed has no headlines.")
    return [settings["title"] + "  *  ".join(headlines)]
