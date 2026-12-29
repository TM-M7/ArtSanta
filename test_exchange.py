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
            app, path=target, bot="DemoTest_bot", admins=["100"], secret=self.key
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
