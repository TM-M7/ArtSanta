"""ArtSanta 2.0. One exhibition per database."""

import hashlib
import hmac
import io
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path

from flask import Flask, Response, abort, g, request
from PIL import Image, ImageOps
from werkzeug.exceptions import HTTPException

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
    INSERT OR IGNORE INTO event VALUES(1,'open');
    """)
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
    text = msg.get("text", "")
    code = None
    reply = f"Твой Telegram ID — {tg}. Для входа запроси код на сайте АртСанта."
    if text.startswith("/start "):
        cid = text[7:]
        write()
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


def decode(file, avatar=False):
    try:
        if file.stream.seek(0, 2) > 8 * 1024**2:
            raise ValueError
        file.stream.seek(0)
        with Image.open(file.stream, formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 12000000 or getattr(im, "is_animated", False):
                raise ValueError
            im.thumbnail((1800, 1800))
            im = ImageOps.exif_transpose(im)
            im.info.clear()
            if avatar:
                return encode(im, 192)
            return encode(im, 1800), encode(im, 440)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        abort(400, "Нужен статичный JPG, PNG или WebP до 8 МиБ и 12 Мп.")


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
    author = nickname() if direct else None
    note = field("note", 250)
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
    for art, thumb in images:
        run("INSERT INTO image(pid,art,thumb) VALUES(?,?,?)", pid, art, thumb)
    quota()
    return {}


def posts(where, *args):
    result = many(
        """SELECT a.id,a.uid,coalesce(p.name,a.author) author,a.note,a.status,a.gift,
       CASE WHEN a.gift=1 THEN t.name END target FROM post a LEFT JOIN person p ON p.id=a.uid
       LEFT JOIN person t ON p.target=t.id WHERE """
        + where
        + " ORDER BY a.id DESC",
        *args,
    )
    for p in result:
        p["images"] = [
            r[0] for r in run("SELECT id FROM image WHERE pid=? ORDER BY id", p["id"])
        ]
    return result


@app.get("/api")
def api():
    run("BEGIN")
    user = me(False)
    result = {
        "phase": stage(),
        "demo": os.getenv("DEMO", "0") == "1",
        "ready": ready(),
        "admin": admin(user),
        "count": one("SELECT count(*) FROM person WHERE status='approved'")[0],
        "posts": posts("a.status='approved' AND (a.gift=0 OR ?='shown')", stage()),
    }
    if user:
        profile = dict(user)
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
        WHERE image.id=? AND (uid=? OR ? OR (status='approved' AND (gift=0 OR ?='shown')))""",
        i,
        user["id"] if user else -1,
        admin(user),
        stage(),
    )
    return webp(row and row[0])


@app.get("/staff")
def staff():
    me(staff=True)
    return {
        "people": many(
            "SELECT id,name,bio,avatar IS NOT NULL pic,status,wish FROM person ORDER BY id DESC"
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
