"""Private, local roster and Telegram media helpers. Never log API URLs."""

import csv
import hashlib
import io
import json
import re
from urllib.error import URLError
from urllib.request import Request, urlopen


def username(value):
    value = re.sub(
        r"^(?:-\s*)?@|^https?://t\.me/", "", value.strip(), flags=re.IGNORECASE
    )
    return value.lower() if re.fullmatch(r"[a-zA-Z0-9_]{4,32}", value) else None


def roster(raw):
    if len(raw) > 1024 * 1024:
        raise ValueError
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    header = [x.strip() for x in next(rows, [])]
    link, ticket = header.index("Ссылка на него"), header.index("Номер участника")
    nick = header.index("Никнейм участника")
    names, numbers = {}, set()
    for row in rows:
        if len(row) <= nick or not row[nick].strip():
            continue
        if len(row) <= max(link, ticket) or not re.fullmatch(
            "[1-9][0-9]{0,3}", row[ticket].strip()
        ):
            raise ValueError
        n = int(row[ticket])
        handle = username(row[link])
        if n in numbers or (handle and handle in names):
            raise ValueError
        numbers.add(n)
        if handle:
            names[handle] = n
    if not names:
        raise ValueError
    return names


def fingerprint(names):
    return hashlib.sha256(json.dumps(names, sort_keys=True).encode()).hexdigest()


def telegram_call(token, method, **fields):
    try:
        req = Request(
            f"https://api.telegram.org/bot{token}/{method}",
            data=json.dumps(fields).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(req, timeout=6) as response:
            result = json.load(response)
        if result["ok"]:
            return result["result"]
    except (OSError, URLError, ValueError, KeyError):
        pass
    raise ValueError("Telegram не подтвердил запрос.")


def fetch_image(token, file_id):
    item = telegram_call(token, "getFile", file_id=file_id)
    path = item.get("file_path", "")
    if (
        not re.fullmatch(
            r"(photos|documents|videos|animations|video|animation)/[a-zA-Z0-9_.-]+",
            path,
        )
        or item.get("file_size", 0) > 8 * 1024**2
    ):
        raise ValueError
    try:
        with urlopen(
            f"https://api.telegram.org/file/bot{token}/{path}", timeout=7
        ) as stream:
            return stream.read(8 * 1024**2 + 1)
    except (OSError, URLError):
        raise ValueError from None
