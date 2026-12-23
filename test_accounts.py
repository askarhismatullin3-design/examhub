import io, json, os, tempfile, unittest
os.environ["EXAMHUB_DB"] = os.path.join(tempfile.mkdtemp(), "t.sqlite")
os.environ.pop("DATABASE_URL", None)
import app

class Client:
    cookie = csrf = ""
    def post(self, path, body=None):
        raw, seen = json.dumps(body or {}).encode(), {}
        env = {"PATH_INFO": path, "REQUEST_METHOD": "POST", "CONTENT_TYPE": "application/json",
               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw),
               "HTTP_COOKIE": self.cookie, "HTTP_X_CSRF_TOKEN": self.csrf}
        def start(status, headers):
            seen.update(status=int(status[:3]), headers=dict(headers))
        data = json.loads(b"".join(app.application(env, start)))
        self.cookie = seen["headers"]["Set-Cookie"].split(";")[0]
        return seen["status"], data
    def open(self):
        self.csrf = self.post("/api/state")[1]["csrf"]
        return self

class AccountTest(unittest.TestCase):
    def test_flow(self):
        first, second = Client().open(), Client().open()
        first.post("/api/profile", {"nickname": "Лис"})
        code = first.post("/api/account/register", {"login": "fox", "password": "12345678"})[1]["code"]
        first.post("/api/account/public", {"public": True})
        self.assertEqual(second.post("/api/account/rating")[1]["top"][0]["name"], "Лис")
        self.assertEqual(second.post("/api/account/login", {"login": "fox", "password": "wrongpass"})[0], 403)
        self.assertEqual(second.post("/api/account/recover",
            {"login": "fox", "password": "newpass123", "code": code})[0], 200)
        self.assertEqual(second.open().post("/api/profile")[1]["nickname"], "Лис")
        third = Client().open()
        for _ in range(5):
            third.post("/api/account/login", {"login": "fox", "password": "wrongpass"})
        self.assertEqual(third.post("/api/account/login", {"login": "fox", "password": "newpass123"})[0], 429)

if __name__ == "__main__":
    unittest.main()
