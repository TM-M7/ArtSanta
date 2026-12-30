"""ArtSanta 2.1. One exhibition per database."""

import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from flask import send_file, Flask, Response, abort, g, request
from PIL import Image, ImageOps
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import HTTPException

from bot_tools import fetch_image, roster, telegram_call, username

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=25 * 1024**2, MAX_FORM_PARTS=24, MAX_FORM_MEMORY_SIZE=256 * 1024
)
base = Path(__file__).resolve().parent
for line in (
    (base / ".env").read_text().splitlines() if (base / ".env").exists() else []
):
    k, sep, v = line.strip().partition("=")
    if sep and k in (
        "HOOK_SECRET",
        "BOT_NAME",
        "ADMIN_IDS",
        "HTTPS",
        "DEMO",
        "DATA_DIR",
    ):
        os.environ.setdefault(k, v)
secret = os.getenv("HOOK_SECRET", "")
bot = os.getenv("BOT_NAME", "").lstrip("@")
admins = os.getenv("ADMIN_IDS", "").split(",")
secure = os.getenv("HTTPS", "1") != "0"
root = Path(os.getenv("DATA_DIR", base / "data"))
root.mkdir(mode=0o700, parents=True, exist_ok=True)
path = root / "santa2.db"
with sqlite3.connect(path) as con:
    con.executescript("""
    CREATE TABLE IF NOT EXISTS person(id INTEGER PRIMARY KEY,tg INTEGER UNIQUE NOT NULL,
        name TEXT NOT NULL,handle TEXT UNIQUE,bio TEXT DEFAULT '',avatar BLOB,
        status TEXT DEFAULT 'none',wish TEXT DEFAULT '',target INTEGER UNIQUE REFERENCES person);
    CREATE TABLE IF NOT EXISTS session(key TEXT PRIMARY KEY,uid INTEGER REFERENCES person,expires INTEGER);
    CREATE TABLE IF NOT EXISTS challenge(id TEXT PRIMARY KEY,browser TEXT,expires INTEGER,tg INTEGER,
        code TEXT,tries INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS rate(key TEXT PRIMARY KEY,n INTEGER,expires INTEGER);
    CREATE TABLE IF NOT EXISTS post(id INTEGER PRIMARY KEY,uid INTEGER REFERENCES person,
        author TEXT,note TEXT,status TEXT,gift INTEGER);
    CREATE UNIQUE INDEX IF NOT EXISTS single_gift ON post(uid) WHERE gift=1 AND status!='rejected';
    CREATE TABLE IF NOT EXISTS image(id INTEGER PRIMARY KEY AUTOINCREMENT,pid INTEGER REFERENCES post ON DELETE CASCADE,
        art BLOB,thumb BLOB);
    CREATE INDEX IF NOT EXISTS album ON image(pid);
    CREATE TABLE IF NOT EXISTS event(id INTEGER PRIMARY KEY,stage TEXT);
    CREATE TABLE IF NOT EXISTS roster(digest TEXT PRIMARY KEY,number INTEGER UNIQUE);
    CREATE TABLE IF NOT EXISTS ticket(tg INTEGER PRIMARY KEY,number INTEGER,status TEXT);
    CREATE UNIQUE INDEX IF NOT EXISTS assigned ON ticket(number) WHERE status='confirmed';
    CREATE TABLE IF NOT EXISTS draft(tg INTEGER PRIMARY KEY,updated INTEGER,nick TEXT,note TEXT,files TEXT DEFAULT '[]');
    CREATE TABLE IF NOT EXISTS seen(tg INTEGER,mid INTEGER,expires INTEGER,PRIMARY KEY(tg,mid));
    INSERT OR IGNORE INTO event VALUES(1,'open');
    """)
    for column, definition in [
        ("year", "INTEGER NOT NULL DEFAULT 2026"),
        ("dedication", "TEXT DEFAULT ''"),
    ]:
        if column not in {c[1] for c in con.execute("PRAGMA table_info(post)")}:
            con.execute(f"ALTER TABLE post ADD COLUMN {column} {definition}")
    if "recipient" not in {c[1] for c in con.execute("PRAGMA table_info(draft)")}:
        con.execute("ALTER TABLE draft ADD COLUMN recipient TEXT")
con.close()


def db():
    if "db" not in g:
        g.db = sqlite3.connect(path, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def run(sql, *args):
    return db().execute(sql, args)


def one(sql, *args):
    return run(sql, *args).fetchone()


def many(sql, *args):
    return [dict(r) for r in run(sql, *args)]


def write():
    run("BEGIN IMMEDIATE")


OPEN_AT = int(datetime.fromisoformat("2027-01-01T00:00:00+03:00").timestamp())


def now():
    return int(time.time())


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def cookie(key):
    return sha(request.cookies.get(key, ""))


def issue(response, name, value, ttl):
    response.set_cookie(
        name, value, secure=secure, httponly=True, samesite="Lax", max_age=ttl
    )
    return response


def stage():
    return one("SELECT stage FROM event")[0]


def admin(user):
    return bool(user and str(user["tg"]) in admins)


def me(required=True, staff=False):
    row = one(
        """SELECT p.id,tg,name,bio,avatar IS NOT NULL AS pic,status,wish,target
        FROM person p JOIN session s ON p.id=s.uid WHERE s.key=? AND expires>?""",
        cookie("sid"),
        now(),
    )
    if required and not row:
        abort(401, "Войди через Telegram.")
    if staff and not admin(row):
        abort(403)
    return row


def limit(key, max_n, seconds):
    run("DELETE FROM rate WHERE expires<=?", now())
    run(
        "INSERT INTO rate VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET n=n+1",
        key,
        now() + seconds,
    )
    if one("SELECT n FROM rate WHERE key=?", key)[0] > max_n:
        abort(429, "Слишком много запросов. Попробуй позже.")


@app.before_request
def guard():
    if request.endpoint == "static" and re.fullmatch(
        r"[0-8]\.webp", request.view_args["filename"]
    ):
        abort(404)
    if (
        request.method == "POST"
        and request.endpoint != "telegram"
        and (
            request.headers.get("X-Santa") != "1"
            or request.headers.get("Sec-Fetch-Site") == "cross-site"
        )
    ):
        abort(403)


@app.errorhandler(HTTPException)
def error(e):
    return {
        "error": {
            413: "Суммарный размер файлов до 24 МиБ.",
            403: "Нет доступа.",
            404: "Не найдено.",
        }.get(e.code, e.description)
    }, e.code


@app.after_request
def finish(r):
    if "db" in g:
        if r.status_code < 400:
            g.db.commit()
        else:
            g.db.rollback()
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
    )
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["X-Content-Type-Options"] = "nosniff"
    if request.endpoint != "static":
        r.headers["Cache-Control"] = "no-store"
    return r


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/admin")
def moderator():
    me(staff=True)
    return home()


def ready():
    return bool(
        re.fullmatch(r"[a-zA-Z0-9_]{5,32}", bot)
        and re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", secret)
    )


@app.post("/auth/start")
def start():
    if not ready():
        abort(503, "Организатор ещё не подключил Telegram.")
    write()
    limit("start:" + str(request.remote_addr), 30, 300)
    run("DELETE FROM session WHERE expires<=?", now())
    run("DELETE FROM challenge WHERE expires<=? OR browser=?", now(), cookie("binding"))
    cid = secrets.token_urlsafe(24)
    binding = secrets.token_urlsafe(32)
    run(
        "INSERT INTO challenge(id,browser,expires) VALUES(?,?,?)",
        cid,
        sha(binding),
        now() + 300,
    )
    return issue(
        app.json.response({"link": f"https://t.me/{bot}?start={cid}"}),
        "binding",
        binding,
        300,
    )


def otp(cid, code):
    return hmac.digest(secret.encode(), (cid + ":" + code).encode(), "sha256").hex()


def install_roster(names):
    run("DELETE FROM roster")
    db().executemany(
        "INSERT INTO roster VALUES(?,?)",
        [(otp("roster", h), n) for h, n in names.items()],
    )


@app.post("/staff/roster")
def upload_roster():
    me(staff=True)
    try:
        names = roster(request.files["csv"].read(1024**2 + 1))
    except (ValueError, KeyError, csv.Error):
        abort(400, "Проверь заголовки, номера и повторы в CSV (UTF-8, до 1 МиБ).")
    write()
    install_roster(names)
    return {"count": len(names)}


def claim(tg):
    return one("SELECT number,status FROM ticket WHERE tg=?", tg)


def match_number(tg, handle):
    prev = claim(tg)
    if prev and prev["status"] in ("confirmed", "blocked"):
        return prev
    handle = username(handle or "")
    found = handle and one(
        "SELECT number FROM roster WHERE digest=?", otp("roster", handle)
    )
    if found and not one(
        "SELECT 1 FROM ticket WHERE number=? AND status='confirmed'", found[0]
    ):
        run("INSERT OR REPLACE INTO ticket VALUES(?,?,'confirmed')", tg, found[0])
    return claim(tg)


def manual(tg, number):
    current = claim(tg)
    if current and current["status"] in ("confirmed", "pending"):
        abort(409, "Номер уже привязан или на проверке.")
    if not re.fullmatch("[1-9][0-9]{0,3}", number):
        abort(400, "Нужен номер от 1 до 9999.")
    run("INSERT OR REPLACE INTO ticket VALUES(?,?,'pending')", tg, int(number))


@app.post("/number")
def number():
    write()
    manual(me()["tg"], field("number", 4, True))
    return {}


@app.post("/staff/number/<int:tg>/<action>")
def review_number(tg, action):
    write()
    me(staff=True)
    t = claim(tg)
    if not t or str(t["number"]) != field("number", 4, True):
        abort(409, "Обнови список.")
    if action == "approve" and t["status"] == "pending":
        try:
            run("UPDATE ticket SET status='confirmed' WHERE tg=?", tg)
        except sqlite3.IntegrityError:
            abort(409, "Этот номер уже закреплён за другим участником.")
    elif action == "reset" and t["status"] != "blocked":
        run("UPDATE ticket SET status='blocked' WHERE tg=?", tg)
    else:
        abort(409, "Обнови список.")
    return {}


def bot_token():
    p = path.parent / "telegram.token"
    return p.read_text().strip() if p.exists() else ""


@app.post("/staff/bot")
def setup_media():
    me(staff=True)
    token = request.form.get("token", "").strip()
    site = request.form.get("site", "").strip().rstrip("/")
    if (
        not ready()
        or not re.fullmatch(r"[0-9]{4,15}:[\w-]{24,100}", token, re.ASCII)
        or not re.fullmatch(r"https://[\w.-]+", site, re.ASCII)
        or site != "https://" + request.host
    ):
        abort(400, "Проверь адрес сайта и токен.")
    tmp = path.parent / ("token-" + secrets.token_hex(12))
    try:
        if telegram_call(token, "getMe")["username"].lower() != bot.lower():
            abort(400, "Это токен другого бота.")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(token)
        if not telegram_call(
            token,
            "setWebhook",
            url=site + "/telegram",
            secret_token=secret,
            allowed_updates=["message"],
            max_connections=1,
        ):
            raise ValueError
        tmp.replace(path.parent / "telegram.token")
    except (ValueError, KeyError, OSError):
        abort(400, "Не удалось подключить бота. Проверь токен и доступ к Telegram.")
    finally:
        tmp.unlink(missing_ok=True)
    return {}


def bot_answer(tg, text, *actions):
    out = {
        "method": "sendMessage",
        "chat_id": tg,
        "text": text,
        "protect_content": True,
    }
    out["reply_markup"] = (
        {
            "keyboard": [[{"text": s} for s in actions]],
            "resize_keyboard": True,
            "one_time_keyboard": True,
        }
        if actions
        else {"remove_keyboard": True}
    )
    return out


def label(t):
    if t and t["status"] != "blocked":
        return f"Твой номер участника — №{t['number']}." + (
            " Ждёт проверки администратором." if t["status"] == "pending" else ""
        )
    return "Пришли свой номер из лички цифрами. Его проверит организатор."


def questionnaire(msg, tg, text, t):
    cancel = "Отмена"
    done = "На проверку"
    start = "Заполнить анкету"

    def ask(s, *options):
        return bot_answer(tg, s, *options, cancel)

    def clear():
        run("DELETE FROM draft WHERE tg=?", tg)

    run("DELETE FROM draft WHERE updated<?", now() - 86400)
    if text in (cancel, "/cancel"):
        clear()
        return bot_answer(tg, "Черновик удалён. Привязка номера сохранена.", start)
    if text in ("/number", "Мой номер"):
        return bot_answer(tg, label(t), start)
    if not t or t["status"] == "blocked":
        if not re.fullmatch("[1-9][0-9]{0,3}", text):
            return bot_answer(tg, "Зимняя выставка • 2026\n" + label(t))
        manual(tg, text)
        t = claim(tg)
        text = start
    draft = one("SELECT * FROM draft WHERE tg=?", tg)
    user = one("SELECT id,name FROM person WHERE tg=?", tg)
    nickname_prompt = "Ваш ник? Напишите его без @, до 24 символов."
    question = "1/3. Кому вы сделали подарок? Напишите ник получателя (до 32 символов)."
    if not draft:
        nick = user["name"] if user else None
        run("INSERT INTO draft(tg,updated,nick) VALUES(?,?,?)", tg, now(), nick)
        return ask(
            label(t)
            + "\n\n"
            + (f"Ваш ник — @{nick}.\n" + question if nick else nickname_prompt)
        )
    if not draft["nick"]:
        nick = text.lstrip("@")
        if not re.fullmatch(r"[\w.-]{1,24}", nick) or text == done:
            return ask(nickname_prompt)
        if one("SELECT 1 FROM person WHERE handle=?", nick.casefold()):
            return ask("Ник занят. Выберите другой.")
        run("UPDATE draft SET nick=?,updated=? WHERE tg=?", nick, now(), tg)
        return ask(question)
    run("UPDATE draft SET updated=? WHERE tg=?", now(), tg)
    if not draft["recipient"]:
        if text in (start, "/form", "/start", done) or not re.fullmatch(
            r"@?[\w.-]{1,32}", text
        ):
            return ask(label(t) + "\n" + question)
        nick = draft["nick"] or (user["name"] if user else None)
        run(
            "UPDATE draft SET recipient=?,nick=? WHERE tg=?", text.lstrip("@"), nick, tg
        )
        if draft["note"] is not None:
            return ask(
                "Черновик сохранён. Пришлите арт или отправьте на проверку.", done
            )
        return ask(
            "2/3. Пришлите описание или пожелание до 250 символов.", "Без описания"
        )
    if text in (start, "/form", "/start"):
        if draft["note"] is None:
            return ask(
                "2/3. Пришлите описание или пожелание до 250 символов.", "Без описания"
            )
        return ask(
            f"Подарок для @{draft['recipient']}. Работ — {len(json.loads(draft['files']))}. Пришлите арт или отправьте на проверку.",
            done,
        )
    if draft["note"] is None:
        if not text or len(text) > 250 or text == done:
            return ask(
                "Пришли текст до 250 символов или пропусти этот шаг.", "Без описания"
            )
        run(
            "UPDATE draft SET note=? WHERE tg=?",
            "" if text == "Без описания" else text,
            tg,
        )
        return ask(
            "3/3. Пришли от 1 до 6 работ. Подойдут JPG, PNG, WebP, GIF или MP4 (H.264). До 8 МиБ и 12 Мп каждое, всего до 24 МиБ. Затем нажми «На проверку». Публикация после одобрения, не раньше 00:00 МСК 1 января 2027."
        )
    files = json.loads(draft["files"])
    if text != done:
        item = (
            msg.get("animation")
            or msg.get("video")
            or (msg.get("photo") or [msg.get("document", {})])[-1]
        )
        if not item.get("file_id") or (
            "document" in msg
            and item.get("mime_type")
            not in (
                "image/png",
                "image/jpeg",
                "image/webp",
                "image/gif",
                "video/mp4",
                "application/octet-stream",
            )
        ):
            return ask("Пришли JPG, PNG, WebP, GIF или MP4 (H.264).", done)
        if (
            len(files) >= 6
            or item.get("file_size", 0) > 8 * 1024**2
            or sum(f[1] for f in files) + item.get("file_size", 0) > 24 * 1024**2
        ):
            return ask(
                "Достигнут лимит размера или количества. Отправь уже добавленные работы или начни заново.",
                done,
            )
        files.append([item["file_id"], item.get("file_size", 0)])
        run("UPDATE draft SET files=? WHERE tg=?", json.dumps(files), tg)
        return ask(
            f"Для @{draft['recipient']} • {label(t)}\n{draft['note']}\nРабот в анкете — {len(files)} из 6. Пришли ещё или отправь на модерацию.",
            done,
        )
    if not files:
        return ask("Прикрепи хотя бы одну работу.")
    token = bot_token()
    if not token:
        return ask(
            "Приём фото временно отключён. Анкета сохранена на сутки. Повтори позже или загрузи арт через сайт.",
            done,
        )
    if (
        user
        and one(
            "SELECT count(*) FROM post WHERE uid=? AND gift=0 AND status='pending'",
            user["id"],
        )[0]
        >= 3
    ):
        return ask("Дождись проверки прошлых заявок.", done)
    # Avoid holding a SQLite write lock during network requests.
    db().commit()
    images = []
    size = 0
    try:
        for file_id, _ in files:
            raw = fetch_image(token, file_id)
            size += len(raw)
            if size > 24 * 1024**2:
                raise ValueError
            images.append(decode(FileStorage(stream=io.BytesIO(raw))))
    except (ValueError, HTTPException):
        return ask(
            "Не удалось получить арт. Проверь формат и размер. Повтори попытку или начни заново.",
            done,
        )
    write()
    current = one("SELECT * FROM draft WHERE tg=?", tg)
    if current != draft and (
        not current
        or any(current[k] != draft[k] for k in ("files", "nick", "note", "recipient"))
    ):
        return {}
    user = one("SELECT id FROM person WHERE tg=?", tg)
    if user:
        uid = user["id"]
    else:
        try:
            uid = run(
                "INSERT INTO person(tg,name,handle) VALUES(?,?,?)",
                tg,
                draft["nick"],
                draft["nick"].casefold(),
            ).lastrowid
        except sqlite3.IntegrityError:
            run("UPDATE draft SET nick=NULL,recipient=NULL WHERE tg=?", tg)
            return ask("Ник уже занят. Введите другой ник.")
    pid = run(
        "INSERT INTO post(uid,dedication,note,status,gift) VALUES(?,?,?,'pending',0)",
        uid,
        draft["recipient"],
        draft["note"],
    ).lastrowid
    for art, thumb in images:
        run("INSERT INTO image(pid,art,thumb) VALUES(?,?,?)", pid, art, thumb)
    try:
        quota()
    except HTTPException:
        db().rollback()
        return ask("На сайте нет места. Свяжись с организатором.", done)
    clear()
    return bot_answer(
        tg,
        f"Пост №{pid} отправлен на проверку. Работ — {len(images)}. Статус появится в кабинете на сайте.",
        start,
        "Мой номер",
    )


@app.post("/telegram")
def telegram():
    if not ready() or not secrets.compare_digest(
        request.headers.get("X-Telegram-Bot-Api-Secret-Token", "").encode(),
        secret.encode(),
    ):
        abort(403)
    msg = request.json.get("message", {})
    chat = msg.get("chat", {})
    tg = chat.get("id")
    if chat.get("type") != "private" or not tg or msg.get("from", {}).get("id") != tg:
        return {}
    text = msg.get("text", "").strip()
    if text == "/id":
        return bot_answer(tg, f"Твой Telegram ID — {tg}.")
    write()
    ticket = match_number(tg, msg["from"].get("username"))
    if not text.startswith("/start "):
        if re.fullmatch(r"[0-9]{6}", text):
            return bot_answer(tg, "Код вводи только на сайте. Не отправляй его в чат.")
        if msg.get("message_id"):
            run("DELETE FROM seen WHERE expires<?", now())
            if not run(
                "INSERT OR IGNORE INTO seen VALUES(?,?,?)",
                tg,
                msg["message_id"],
                now() + 86400,
            ).rowcount:
                return {}
        return questionnaire(msg, tg, text, ticket)
    code = None
    reply = f"Твой Telegram ID — {tg}. Для входа запроси код на сайте АртСанта."
    if text.startswith("/start "):
        cid = text[7:]
        if not one(
            "SELECT 1 FROM challenge WHERE id=? AND expires>? AND tg IS NULL",
            cid,
            now(),
        ):
            return {}
        limit("tg:" + str(tg), 8, 300)
        code = f"{secrets.randbelow(1000000):06d}"
        run("UPDATE challenge SET tg=?,code=? WHERE id=?", tg, otp(cid, code), cid)
        reply = f"Код АртСанты — {code}. Действует до 5 минут с момента запроса. Вводи только на сайте, где сам запросил вход. Никому не пересылай."
    response = {
        "method": "sendMessage",
        "chat_id": tg,
        "text": reply,
        "protect_content": True,
    }
    if code is not None:
        response["reply_markup"] = {
            "inline_keyboard": [
                [{"text": "Скопировать код", "copy_text": {"text": code}}]
            ]
        }
    return response


def field(key, n, required=False):
    value = request.form.get(key, "").strip()
    if (required and not value) or len(value) > n or "\x00" in value:
        abort(400, f"Проверь поле {key}, максимум {n} символов.")
    return value


def nickname():
    name = field("name", 24, True)
    if not re.fullmatch(r"[\w.-]{1,24}", name):
        abort(400, "Для ника используй буквы, цифры, точку, дефис или _.")
    return name


@app.post("/auth/verify")
def verify():
    code = field("code", 6, True)
    write()
    c = one(
        "SELECT * FROM challenge WHERE browser=? AND expires>? AND tries<5",
        cookie("binding"),
        now(),
    )
    if not c:
        abort(401, "Запроси новый код.")
    if not c["tg"]:
        abort(400, "Нажми «Запустить» в Telegram.")
    if not secrets.compare_digest(c["code"], otp(c["id"], code)):
        run("UPDATE challenge SET tries=tries+1 WHERE id=?", c["id"])
        db().commit()
        abort(401, "Неверный код. Осталось попыток — " + str(4 - c["tries"]))
    person = one("SELECT id FROM person WHERE tg=?", c["tg"])
    if not person:
        if not request.form.get("name"):
            return {"needName": True}
        name = nickname()
        try:
            uid = run(
                "INSERT INTO person(tg,name,handle) VALUES(?,?,?)",
                c["tg"],
                name,
                name.casefold(),
            ).lastrowid
        except sqlite3.IntegrityError:
            abort(409, "Ник занят.")
    else:
        uid = person[0]
    run("DELETE FROM challenge WHERE tg=?", c["tg"])
    run("DELETE FROM session WHERE key=?", cookie("sid"))
    key = secrets.token_urlsafe(32)
    ttl = 30 * 86400
    run("INSERT INTO session VALUES(?,?,?)", sha(key), uid, now() + ttl)
    response = app.json.response({})
    response.delete_cookie("binding")
    return issue(response, "sid", key, ttl)


@app.post("/logout")
def logout():
    run("DELETE FROM session WHERE key=?", cookie("sid"))
    response = app.json.response({})
    response.delete_cookie("sid")
    return response


def encode(im, size):
    im.thumbnail((size, size))
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=88)
    return buf.getvalue()


def boxes(data):
    while data:
        if len(data) < 8:
            raise ValueError
        n = int.from_bytes(data[:4], "big")
        header = 8
        if n == 1:
            n = int.from_bytes(data[8:16], "big")
            header = 16
        elif not n:
            n = len(data)
        if not header <= n <= len(data):
            raise ValueError
        yield bytes(data[4:8]), data[header:n]
        data = data[n:]


def mp4_preview(raw):
    # Read the ISO BMFF video sample description without decoding untrusted video on the host.
    def child(data, kind):
        for key, payload in boxes(data):
            if key == kind:
                return payload
        raise ValueError

    data = memoryview(raw)
    if len(child(data, b"ftyp")) < 8 or not child(data, b"mdat"):
        raise ValueError
    for kind, track in boxes(child(data, b"moov")):
        if kind != b"trak":
            continue
        media = child(track, b"mdia")
        if child(media, b"hdlr")[8:12] != b"vide":
            continue
        table = child(child(media, b"minf"), b"stbl")
        description = child(table, b"stsd")
        for codec, sample in boxes(description[8:]):
            if codec not in (b"avc1", b"avc3") or len(sample) < 86:
                continue
            width = int.from_bytes(sample[24:26], "big")
            height = int.from_bytes(sample[26:28], "big")
            if (
                not width
                or not height
                or width * height > 12000000
                or not child(sample[78:], b"avcC")
            ):
                raise ValueError
            from PIL import ImageDraw

            cover = Image.new("RGB", (440, 360), "#123c33")
            draw = ImageDraw.Draw(cover)
            draw.ellipse((154, 87, 286, 219), outline="#ffdfa1", width=4)
            draw.polygon([(204, 120), (204, 186), (255, 153)], fill="#ffdfa1")
            draw.text((220, 263), "MP4", anchor="mm", fill="white", font_size=28)
            return encode(cover, 440)
    raise ValueError


def media_type(header):
    if header[4:8] == b"ftyp":
        return "video/mp4"
    if header[:3] == b"GIF":
        return "image/gif"
    return "image/webp"


def decode(file, avatar=False):
    try:
        if file.stream.seek(0, 2) > 8 * 1024**2:
            raise ValueError
        file.stream.seek(0)
        raw = file.stream.read()
        if not avatar and raw[4:8] == b"ftyp":
            return raw, mp4_preview(raw)
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP", "GIF"]) as im:
            if im.format == "GIF" and not avatar:
                if im.width * im.height > 12000000 or not raw.endswith(b";"):
                    raise ValueError
                thumb = encode(im.convert("RGBA"), 440)
                for frame in range(1, 501):
                    try:
                        im.seek(frame)
                    except EOFError:
                        return raw, thumb
                    if frame == 500 or im.width * im.height * (frame + 1) > 150000000:
                        raise ValueError
                raise ValueError
            if im.width * im.height > 12000000 or getattr(im, "is_animated", False):
                raise ValueError
            im.thumbnail((1800, 1800))
            im = ImageOps.exif_transpose(im)
            im.info.clear()
            if avatar:
                return encode(im, 192)
            return encode(im, 1800), encode(im, 440)
    except (
        OSError,
        SyntaxError,
        ValueError,
        IndexError,
        EOFError,
        Image.DecompressionBombError,
    ):
        abort(
            400,
            "Для аватара нужен статичный JPG, PNG или WebP."
            if avatar
            else "Проверь файл. Поддерживаются JPG, PNG, WebP, GIF до 500 кадров и MP4 (H.264), до 8 МиБ и 12 Мп.",
        )


def quota():
    if (
        one("SELECT coalesce(sum(length(art)+length(thumb)),0) FROM image")[0]
        > 650 * 1024**2
    ):
        abort(507, "Попроси организатора освободить место.")


@app.post("/profile/<int:uid>")
def profile(uid):
    user = me()
    staff = admin(user)
    if uid != user["id"] and not staff:
        abort(403)
    bio = field("bio", 500)
    f = request.files.get("avatar")
    avatar = decode(f, True) if f else None
    write()
    if staff and "name" in request.form:
        name = nickname()
        try:
            run(
                "UPDATE person SET name=?,handle=? WHERE id=?",
                name,
                name.casefold(),
                uid,
            )
        except sqlite3.IntegrityError:
            abort(409, "Ник занят.")
    if avatar or "clear" in request.form:
        run("UPDATE person SET avatar=? WHERE id=?", avatar, uid)
    run("UPDATE person SET bio=? WHERE id=?", bio, uid)
    return {}


@app.post("/join")
def join():
    write()
    user = me()
    if stage() != "open" or user["status"] not in ("none", "rejected"):
        abort(409, "Приём заявок закрыт или заявка уже подана.")
    run(
        "UPDATE person SET status='pending',wish=? WHERE id=?",
        field("wish", 600, True),
        user["id"],
    )
    return {}


@app.post("/submit")
def submit():
    user = me()
    direct = "direct" in request.form
    if direct and not admin(user):
        abort(403)
    gift = int("gift" in request.form and not direct)
    author = (
        (nickname() if request.form.get("name") else user["name"]) if direct else None
    )
    note = field("note", 250)
    dedication = field("dedication", 33).lstrip("@") if not gift else ""
    files = request.files.getlist("art")
    if not 1 <= len(files) <= 6:
        abort(400, "Выбери от 1 до 6 работ.")
    if not direct:
        limit("upload:" + str(user["id"]), 12, 3600)
        db().commit()
        if (
            one(
                "SELECT count(*) FROM post WHERE uid=? AND status='pending' AND gift=?",
                user["id"],
                gift,
            )[0]
            >= 3
        ):
            abort(409, "Дождись проверки предыдущих заявок.")
    images = [decode(f) for f in files]
    write()
    user = me()
    if gift and (stage() != "drawn" or not user["target"]):
        abort(403)
    uid = user["id"]
    if direct:
        match = one("SELECT id FROM person WHERE handle=?", author.casefold())
        uid = match[0] if match else None
    try:
        pid = run(
            "INSERT INTO post(uid,author,note,status,gift) VALUES(?,?,?,?,?)",
            uid,
            author,
            note,
            "approved" if direct else "pending",
            gift,
        ).lastrowid
    except sqlite3.IntegrityError:
        abort(409, "Подарок уже отправлен.")
    run("UPDATE post SET dedication=? WHERE id=?", dedication, pid)
    for art, thumb in images:
        run("INSERT INTO image(pid,art,thumb) VALUES(?,?,?)", pid, art, thumb)
    quota()
    return {}


def posts(where, *args):
    result = many(
        """SELECT a.id,a.uid,coalesce(p.name,a.author) author,a.note,a.status,a.gift,a.year,
       CASE WHEN a.gift=1 THEN t.name ELSE a.dedication END target FROM post a LEFT JOIN person p ON p.id=a.uid
       LEFT JOIN person t ON p.target=t.id WHERE """
        + where
        + " ORDER BY a.id DESC",
        *args,
    )
    for p in result:
        files = run(
            "SELECT id,substr(art,1,8) FROM image WHERE pid=? ORDER BY id", p["id"]
        ).fetchall()
        p["images"] = [r[0] for r in files]
        p["types"] = [media_type(r[1]) for r in files]
    return result


@app.get("/api")
def api():
    run("BEGIN")
    user = me(False)
    remaining = max(0, OPEN_AT - now())
    result = {
        "opensIn": remaining,
        "phase": stage(),
        "demo": os.getenv("DEMO", "0") == "1",
        "ready": ready(),
        "bot": bot if ready() and bot_token() else None,
        "admin": admin(user),
        "count": one("SELECT count(*) FROM person WHERE status='approved'")[0],
        "posts": []
        if remaining
        else posts("a.status='approved' AND (a.gift=0 OR ?='shown')", stage()),
    }
    if user:
        profile = dict(user)
        t = claim(user["tg"])
        profile["ticket"] = dict(t) if t and t["status"] != "blocked" else None
        del profile["tg"]
        profile["target"] = (
            dict(one("SELECT name,wish FROM person WHERE id=?", user["target"]))
            if user["target"]
            else None
        )
        result.update(user=profile, mine=posts("a.uid=?", user["id"]))
    return result


@app.get("/person/<int:uid>")
def person(uid):
    row = one("SELECT name,bio,avatar IS NOT NULL AS pic FROM person WHERE id=?", uid)
    if not row:
        abort(404)
    return dict(row)


def webp(blob):
    if not blob:
        abort(404)
    return Response(blob, mimetype="image/webp")


@app.get("/avatar/<int:uid>")
def avatar(uid):
    row = one("SELECT avatar FROM person WHERE id=?", uid)
    return webp(row and row[0])


@app.get("/image/<int:i>")
def image(i):
    col = "thumb" if "small" in request.args else "art"
    user = me(False)
    row = one(
        f"""SELECT {col} FROM image JOIN post ON post.id=image.pid
        WHERE image.id=? AND (uid=? OR ? OR (? AND status='approved' AND (gift=0 OR ?='shown')))""",
        i,
        user["id"] if user else -1,
        admin(user),
        now() >= OPEN_AT,
        stage(),
    )
    if not row:
        abort(404)
    mime = media_type(row[0])
    if mime == "video/mp4":
        return send_file(
            io.BytesIO(row[0]), mimetype=mime, conditional=True, download_name="art.mp4"
        )
    return Response(row[0], mimetype=mime)


@app.get("/staff")
def staff():
    me(staff=True)
    return {
        "roster": one("SELECT count(*) FROM roster")[0],
        "media": bool(bot_token()),
        "bot": bot,
        "tickets": many(
            "SELECT p.id uid,ticket.tg,number,ticket.status,p.name FROM ticket LEFT JOIN person p ON p.tg=ticket.tg WHERE ticket.status!='blocked' ORDER BY ticket.status DESC,number"
        ),
        "people": many(
            "SELECT p.id,p.name,p.bio,p.avatar IS NOT NULL pic,p.status,p.wish,t.number,t.status ticket_status FROM person p LEFT JOIN ticket t ON p.tg=t.tg AND t.status!='blocked' ORDER BY p.id DESC"
        ),
        "posts": posts("a.status!='rejected'"),
        "phase": stage(),
    }


@app.post("/staff/user/<int:uid>/<action>")
def change(uid, action):
    write()
    me(staff=True)
    if action == "reset":
        run("DELETE FROM session WHERE uid=?", uid)
        run("DELETE FROM challenge WHERE tg=(SELECT tg FROM person WHERE id=?)", uid)
    elif action in ("approved", "rejected") and stage() == "open":
        if not run(
            "UPDATE person SET status=? WHERE id=? AND status='pending'", action, uid
        ).rowcount:
            abort(409, "Заявка уже рассмотрена.")
    else:
        abort(409, "Набор завершён.")
    return {}


@app.post("/staff/post/<int:pid>/<action>")
def moderate(pid, action):
    write()
    me(staff=True)
    if not one("SELECT id FROM post WHERE id=? AND status!='rejected'", pid):
        abort(404)
    if action == "rejected":
        run("DELETE FROM image WHERE pid=?", pid)
        run("UPDATE post SET status='rejected' WHERE id=?", pid)
    elif action == "approved":
        if "dedication" in request.form:
            run(
                "UPDATE post SET dedication=? WHERE id=? AND gift=0",
                field("dedication", 33).lstrip("@"),
                pid,
            )
        for i in request.form.getlist("remove"):
            run("DELETE FROM image WHERE pid=? AND id=?", pid, i)
        if not one("SELECT id FROM image WHERE pid=?", pid):
            abort(400, "Оставь хотя бы один арт.")
        run(
            "UPDATE post SET status='approved',note=? WHERE id=?",
            field("note", 250),
            pid,
        )
    else:
        abort(404)
    return {}


@app.post("/staff/<action>")
def event(action):
    write()
    me(staff=True)
    if action == "draw" and stage() == "open":
        if one("SELECT id FROM person WHERE status='pending'"):
            abort(409, "Сначала проверь заявки на участие.")
        ids = [r[0] for r in run("SELECT id FROM person WHERE status='approved'")]
        if len(ids) < 2:
            abort(409, "Нужно минимум два участника.")
        secrets.SystemRandom().shuffle(ids)
        db().executemany(
            "UPDATE person SET target=? WHERE id=?", zip(ids[1:] + ids[:1], ids)
        )
        run("UPDATE event SET stage='drawn'")
    elif action == "reveal" and stage() == "drawn":
        if (
            one("""SELECT id FROM person WHERE target IS NOT NULL AND id NOT IN
           (SELECT uid FROM post WHERE gift=1 AND status='approved')""")
            and "partial" not in request.form
        ):
            abort(409, "Не все подарки одобрены. Можно открыть выставку досрочно.")
        run("UPDATE event SET stage='shown'")
    else:
        abort(409, "Этап уже завершён.")
    return {}
