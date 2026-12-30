from app.sdk import ModuleError


async def update(settings, web):
    headers = {"Authorization": f"Bearer {settings['token']}"} if settings["token"] else None
    value = await web.get_json(settings["url"], headers=headers)
    for step in filter(None, settings["path"].split(".")):
        try:
            value = value[int(step)] if isinstance(value, list) else value[step]
        except (KeyError, IndexError, TypeError, ValueError) as err:
            raise ModuleError(f"The answer has nothing at '{step}'.") from err
    if value is None or isinstance(value, dict | list):
        raise ModuleError("There is no single value there. Check where the value is.")
    if settings["decimals"] is not None:
        try:
            value = f"{float(value):.{settings['decimals']}f}"
        except ValueError as err:
            raise ModuleError(f"'{value}' is not a number.") from err
    return [f"{settings['before']}{value}{settings['after']}"]
