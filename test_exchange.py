import io
import os
import re
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


class Exchange(unittest.TestCase):
    def setUp(self):
        import app

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        import sqlite3

        target = Path(self.tmp.name) / "test.db"
        with (
            closing(sqlite3.connect(app.path)) as source,
            closing(sqlite3.connect(target)) as copy,
            copy,
        ):
            for (sql,) in source.execute(
                "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY type DESC"
            ):
                copy.execute(sql)
            copy.execute("INSERT INTO event VALUES (1,'open')")
        self.key = os.urandom(24).hex()
        config = patch.multiple(
            app,
            OPEN_AT=0,
            path=target,
            bot="DemoTest_bot",
            admins=["100"],
            secret=self.key,
        )
        config.start()
        self.addCleanup(config.stop)
        self.app = app.app
        self.app.testing = True
        self.guest = self.app.test_client()

    def post(self, c, path, expected=200, **fields):
        res = c.post(path, headers={"X-Santa": "1"}, data=fields)
        self.assertEqual(res.status_code, expected, (path, res.data[:200]))
        return res.json

    def request_code(self, c, id):
        link = self.post(c, "/auth/start")["link"]
        msg = {
            "chat": {"type": "private", "id": id},
            "from": {"id": id},
            "text": "/start " + link.split("=")[-1],
        }
        self.assertEqual(c.post("/telegram", json={"message": msg}).status_code, 403)
        res = c.post(
            "/telegram",
            json={"message": msg},
            headers={"X-Telegram-Bot-Api-Secret-Token": self.key},
        )
        code = re.search(r"\d{6}", res.json["text"])[0]
        button = res.json["reply_markup"]["inline_keyboard"][0][0]
        self.assertEqual(button["copy_text"]["text"], code)
        return code

    def login(self, id):
        c = self.app.test_client()
        code = self.request_code(c, id)
        self.post(c, "/auth/verify", code=code, name="fox" + str(id))
        return c

    def art(self):
        return io.BytesIO(Path("static/0.webp").read_bytes()), "fox.webp"

    def test_auth(self):
        c = self.app.test_client()
        code = self.request_code(c, 10)
        self.post(self.guest, "/auth/verify", 401, code=code)
        for _ in range(5):
            self.post(c, "/auth/verify", 401, code="xxxxxx")
        self.post(c, "/auth/verify", 401, code=code)
        code = self.request_code(c, 10)
        self.assertTrue(self.post(c, "/auth/verify", code=code)["needName"])
        self.post(c, "/auth/verify", code=code, name="Лиса")
        self.post(c, "/auth/verify", 401, code=code)
        self.assertEqual(c.post("/logout").status_code, 403)
        self.assertEqual(c.get("/admin").status_code, 403)
        self.post(c, "/staff/draw", 403)
        self.assertEqual(self.login(10).get("/api").json["user"]["name"], "Лиса")
        self.post(self.login(100), "/staff/user/1/reset")
        self.assertNotIn("user", c.get("/api").json)

    def test_album(self):
        a = self.login(100)
        c = self.login(200)
        self.post(c, "/profile/2", bio="ok", avatar=self.art())
        self.post(c, "/profile/1", 403, bio="no")
        self.post(a, "/profile/2", name="Snow", bio="hi", clear="1")
        self.assertEqual(
            c.get("/person/2").json, {"name": "Snow", "bio": "hi", "pic": 0}
        )
        self.post(c, "/submit", 403, direct="1")
        self.post(c, "/submit", 400, note="a" * 251, art=self.art())
        self.post(c, "/submit", 400, art=(io.BytesIO(b"fake"), "x.png"))
        self.post(c, "/submit", art=[self.art(), self.art()], note="hi")
        self.assertEqual(self.guest.get("/image/1").status_code, 404)
        self.assertEqual(c.get("/image/1").status_code, 200)
        self.post(a, "/staff/post/1/approved", 400, remove=["1", "2"])
        self.post(a, "/staff/post/1/approved", note="Edited", remove="1")
        post = self.guest.get("/api").json["posts"][0]
        self.assertEqual(post["images"], [2])
        self.assertEqual(post["note"], "Edited")
        self.assertEqual(self.guest.get("/image/1").status_code, 404)
        self.assertEqual(self.guest.get("/image/2?small").status_code, 200)
        self.post(a, "/submit", direct="1", name="Artist", art=self.art())
        self.assertEqual(len(self.guest.get("/api").json["posts"]), 2)
        self.post(a, "/staff/post/1/rejected")
        self.assertEqual(self.guest.get("/image/2").status_code, 404)

    def test_draw(self):
        a = self.login(100)
        clients = [self.login(i) for i in range(1, 5)]
        for i, c in enumerate(clients, 2):
            self.post(c, "/join", wish="рисунок")
            self.post(a, f"/staff/user/{i}/approved")
        self.post(a, "/staff/draw")
        self.post(a, "/staff/draw", 409)
        self.post(a, "/staff/reveal", 409)
        targets = set()
        for i, c in enumerate(clients, 1):
            u = c.get("/api").json["user"]
            self.assertNotEqual(u["name"], u["target"]["name"])
            targets.add(u["target"]["name"])
            self.post(c, "/submit", art=self.art(), gift="1")
            self.post(a, f"/staff/post/{i}/approved", note="gift")
            self.assertEqual(clients[i % 4].get(f"/image/{i}").status_code, 404)
        self.assertEqual(len(targets), 4)
        self.assertEqual(self.guest.get("/api").json["posts"], [])
        self.post(a, "/staff/reveal")
        self.assertEqual(len(self.guest.get("/api").json["posts"]), 4)

    def chat(self, tg, text="", handle="", **extra):
        msg = {
            "chat": {"type": "private", "id": tg},
            "from": {"id": tg, "username": handle},
            "text": text,
            **extra,
        }
        res = self.guest.post(
            "/telegram",
            json={"message": msg},
            headers={"X-Telegram-Bot-Api-Secret-Token": self.key},
        )
        self.assertEqual(res.status_code, 200)
        return res.json.get("text", "")

    def test_number(self):
        a = self.login(100)

        def csv_file(row):
            return io.BytesIO(
                (
                    "Никнейм участника,Ссылка на него,Номер участника,Пара 1\n" + row
                ).encode()
            ), "table.csv"

        self.post(self.guest, "/staff/roster", 401)
        self.assertEqual(
            self.post(
                a, "/staff/roster", csv=csv_file("N,- @Snow_fox,10,10→41\nB,-,11\n,,12")
            )["count"],
            1,
        )
        self.post(
            a, "/staff/roster", 400, csv=csv_file("N,@Snow_fox,11\nZ,@snow_fox,52")
        )
        self.assertIn("№10", self.chat(20, "Привет", "SNOW_fox"))
        self.assertIn("№10", self.chat(20, "/number", "changed"))
        self.assertNotIn("№10", self.chat(21, "/start", "Snow_fox"))
        self.assertIn("проверки", self.chat(21, "10"))
        self.post(a, "/staff/number/21/approve", 409, number="10")
        self.post(a, "/staff/number/21/reset", number="10")
        c = self.login(21)
        self.post(c, "/number", number="99")
        self.post(c, "/staff/number/21/approve", 403, number="99")
        self.post(a, "/staff/number/21/approve", number="99")
        self.assertEqual(
            c.get("/api").json["user"]["ticket"], {"number": 99, "status": "confirmed"}
        )
        self.assertNotIn("ticket", self.guest.get("/api").text)
        self.assertNotIn("ticket", self.guest.get("/person/2").text)
        self.assertIn("№99", self.chat(21, "/number"))

    def test_wizard(self):
        a = self.login(100)
        self.assertIn("цифрами", self.chat(345, "/start"))
        self.assertIn("Ваш ник", self.chat(345, "15"))
        self.assertIn("Кому вы сделали подарок?", self.chat(345, "Художник"))
        self.assertIn("2/3", self.chat(345, "Лиса"))
        self.assertIn("250", self.chat(345, "x" * 251))
        self.assertIn("3/3", self.chat(345, "Уютная зима"))
        self.assertIn("хотя бы", self.chat(345, "На проверку"))
        for i in range(1, 7):
            self.assertIn(
                f"{i} из 6", self.chat(345, message_id=i, photo=[{"file_id": str(i)}])
            )
        self.assertEqual("", self.chat(345, message_id=6, photo=[{"file_id": "6"}]))
        self.assertIn("лимит", self.chat(345, photo=[{"file_id": "7"}]))
        self.assertIn("отключён", self.chat(345, "На проверку"))
        with (
            patch("app.bot_token", return_value="dummy"),
            patch("app.fetch_image", return_value=self.art()[0].read()),
        ):
            self.assertIn("отправлен", self.chat(345, "На проверку"))
        self.assertFalse(self.guest.get("/api").json["posts"])
        p = a.get("/staff").json["posts"][0]
        self.assertEqual(len(p["images"]), 6)
        self.assertEqual(p["target"], "Лиса")
        self.assertEqual(p["author"], "Художник")
        self.post(a, "/staff/post/1/approved", note=p["note"], dedication="Мята")
        self.assertEqual(self.guest.get("/api").json["posts"][0]["target"], "Мята")
        self.assertEqual(self.login(345).get("/api").json["user"]["name"], p["author"])

    def test_token(self):
        a = self.login(100)
        fields = {"token": "12345:" + "a" * 30, "site": "https://localhost"}
        self.post(self.guest, "/staff/bot", 401, **fields)
        with patch("app.telegram_call", return_value={"username": "other"}):
            self.post(a, "/staff/bot", 400, **fields)
        with patch(
            "app.telegram_call", side_effect=[{"username": "DemoTest_bot"}, True]
        ):
            self.post(a, "/staff/bot", **fields)
        self.assertTrue(a.get("/staff").json["media"])
        self.assertNotIn(fields["token"], a.get("/staff").text)

    def test_midnight(self):
        import app

        a = self.login(100)
        c = self.login(20)
        self.post(c, "/submit", art=self.art())
        self.post(a, "/staff/post/1/approved", note="hidden")
        self.post(a, "/submit", direct="1", name="A", art=self.art())
        with patch.object(app, "OPEN_AT", app.now() + 60) as opening:
            with patch.object(app, "now", return_value=opening - 1):
                self.assertEqual(self.guest.get("/api").json["posts"], [])
                self.assertEqual(self.guest.get("/image/1?small").status_code, 404)
                self.assertEqual(self.guest.get("/image/1").status_code, 404)
                self.assertEqual(c.get("/image/2").status_code, 404)
                self.assertEqual(c.get("/image/1").status_code, 200)
                self.assertEqual(a.get("/image/1").status_code, 200)
            with patch.object(app, "now", return_value=opening):
                self.assertEqual(len(self.guest.get("/api").json["posts"]), 2)
                self.assertEqual(self.guest.get("/image/1").status_code, 200)

    def test_animation(self):
        from PIL import Image

        f = io.BytesIO()
        Image.new("RGB", (20, 20), "red").save(
            f,
            "GIF",
            save_all=True,
            append_images=[Image.new("RGB", (20, 20), "blue")],
            duration=100,
        )
        f.seek(0)
        a = self.login(100)
        self.post(a, "/submit", 400, art=(io.BytesIO(b"0000ftypjunk"), "bad.mp4"))
        self.post(a, "/submit", art=[(f, "animation.gif"), self.art()])
        self.assertEqual(self.guest.get("/image/1").status_code, 404)
        self.assertEqual(a.get("/image/1").mimetype, "image/gif")
        self.assertEqual(a.get("/image/1?small").mimetype, "image/webp")
        self.assertEqual(Image.open(io.BytesIO(a.get("/image/1").data)).n_frames, 2)
