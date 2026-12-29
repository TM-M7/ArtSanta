"""Configure a dedicated Telegram bot without persisting its token."""

import json
import re
import secrets
from getpass import getpass
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def main():
    directory = Path(__file__).resolve().parent
    destination = directory / ".env"
    if destination.exists():
        raise SystemExit(
            "Файл .env уже существует. Сохрани его под другим именем перед перенастройкой."
        )
    site = input("Публичный HTTPS-адрес сайта: ").strip().rstrip("/")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+", site):
        raise SystemExit("Нужен HTTPS-адрес без пути.")
    token = getpass("Токен отдельного бота из @BotFather (ввод скрыт): ").strip()
    if not re.fullmatch(r"[0-9]+:[a-zA-Z0-9_-]+", token):
        raise SystemExit("Проверь формат токена.")

    def call(method, **data):
        req = Request(
            "https://api.telegram.org/bot" + token + "/" + method,
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(req, timeout=18) as res:
                response = json.load(res)
        except (URLError, ValueError, TimeoutError):
            raise SystemExit(
                "Telegram не подтвердил запрос. Проверь токен, адрес и интернет."
            ) from None
        if not response["ok"]:
            raise SystemExit("Telegram отклонил запрос.")
        return response["result"]

    name = call("getMe")["username"]
    if call("getWebhookInfo")["url"]:
        if input("У @" + name + " уже есть вебхук. Заменить его? Введи ДА: ") != "ДА":
            return
    ids = input(
        "Числовой Telegram ID админа, можно оставить пустым до команды /id: "
    ).strip()
    if ids and not re.fullmatch(r"[1-9][0-9]{0,18}", ids):
        raise SystemExit("Нужен числовой ID.")
    secret = secrets.token_urlsafe(36)
    with destination.open("x") as out:
        destination.chmod(0o600)
        out.write(
            f"BOT_NAME={name}\nHOOK_SECRET={secret}\nADMIN_IDS={ids}\nHTTPS=1\nDEMO=0\n"
        )
    call(
        "setWebhook",
        url=site + "/telegram",
        secret_token=secret,
        allowed_updates=["message"],
        max_connections=2,
    )
    if call("getWebhookInfo")["url"] != site + "/telegram":
        raise SystemExit("Проверь webhook.")
    print("Вебхук подключён. Перезапусти сайт, затем отправь /id боту @" + name + ".")


if __name__ == "__main__":
    main()
