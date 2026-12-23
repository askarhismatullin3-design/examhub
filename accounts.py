"""Вход, восстановление доступа и добровольный рейтинг.
Аккаунт ссылается на уже существующий профиль, поэтому история сохраняется."""
import hashlib, hmac, json, re, secrets, time, uuid

def digest(secret, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", secret.encode(), bytes.fromhex(salt), 200_000).hex()

def matches(secret, stored):
    return hmac.compare_digest(digest(secret, stored.split("$")[0]), stored)

def solved(profile):
    """Подборка засчитывается, если завершена без пропусков, в ней от 5 заданий
    и они не входили в уже засчитанные подборки (защита от повторов)."""
    used, count = set(profile.get("counted", [])), profile.get("solved", 0)
    for run in profile["runs"].values():
        ids = set(run["ids"])
        if run.get("finished") and len(ids) >= 5 and not ids & used:
            used |= ids
            count += 1
    profile["counted"], profile["solved"] = sorted(used), count
    return count

def handle(path, body, profile, pid, con, sql):
    """Возвращает (ответ, HTTP-статус, новый id профиля или None).
    Ошибки возвращаются, а не выбрасываются, чтобы счётчик неудач сохранился."""
    def error(text, status=400):
        return {"error": text}, status, None
    action = path.rsplit("/", 1)[1]
    if action == "logout":
        return {"ok": True}, 200, uuid.uuid4().hex
    if action == "public":
        if body.get("public") and not profile.get("nickname"):
            return error("Сначала сохраните псевдоним.")
        profile["public"] = body.get("public") is True
        action = "rating"
    if action == "rating":
        mine = solved(profile)
        others = []
        for key, data in sql(con, "SELECT id,data FROM web_profiles").fetchall():
            other = json.loads(data)
            if key != pid and other.get("public"):
                others.append((other.get("nickname") or "Ученик", solved(other)))
        rows = sorted(others + ([(profile.get("nickname"), mine)] if profile.get("public") else []),
                      key=lambda r: -r[1])
        return dict(top=[dict(name=n, solved=s) for n, s in rows[:20]], solved=mine,
                    place=1 + sum(s > mine for _, s in others), public=profile.get("public", False),
                    login=profile.get("login", "")), 200, None
    if action not in ("register", "login", "recover"):
        return error("Страница не найдена.", 404)
    login = str(body.get("login", "")).strip().lower()
    password = str(body.get("password", ""))
    if not re.fullmatch("[a-z0-9_]{3,30}", login):
        return error("Логин: 3–30 латинских букв, цифр или _.")
    if not 8 <= len(password) <= 128:
        return error("Пароль: от 8 до 128 символов.")
    code = secrets.token_hex(10)
    if action == "register":
        if profile.get("login"):
            return error("У этого профиля уже есть аккаунт.", 409)
        added = sql(con, "INSERT INTO web_accounts (login,password,recovery,profile,fails,locked) "
                    "VALUES (?,?,?,?,0,0) ON CONFLICT (login) DO NOTHING",
                    (login, digest(password), digest(code), pid))
        if added.rowcount != 1:
            return error("Логин занят.", 409)
        profile["login"] = login
        return {"code": code}, 200, None
    import os
    row = sql(con, "SELECT password,recovery,profile,fails,locked FROM web_accounts WHERE login=?"
              + (" FOR UPDATE" if os.environ.get("DATABASE_URL") else ""), (login,)).fetchone()
    if row and row[4] > time.time():
        return error("Слишком много попыток. Подождите 15 минут.", 429)
    secret, stored = (password, row and row[0]) if action == "login" else (str(body.get("code", "")).strip(), row and row[1])
    if not row or not matches(secret, stored):
        if row:
            fails = row[3] + 1
            sql(con, "UPDATE web_accounts SET fails=?,locked=? WHERE login=?",
                (fails % 5, time.time() + 900 if fails >= 5 else 0, login))
        return error("Неверный логин, пароль или код.", 403)
    sql(con, "UPDATE web_accounts SET fails=0,locked=0 WHERE login=?", (login,))
    if action == "recover":
        sql(con, "UPDATE web_accounts SET password=?,recovery=? WHERE login=?",
            (digest(password), digest(code), login))
        return {"code": code}, 200, row[2]
    return {"ok": True}, 200, row[2]
