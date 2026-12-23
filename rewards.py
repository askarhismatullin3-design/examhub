"""Очки, оформление профиля и разбор ошибок.

Баланс нигде не хранится: он вычисляется из истории попыток и списка покупок.
Поэтому старые профили получают очки без миграции, а повтор запроса ничего не меняет.
"""
from datetime import datetime, timedelta, timezone
from gemini import Problem

POINTS = {"Простой": 10, "Обычный": 20, "Базовая": 20, "Сложный": 35, "Профильная": 35}
SHOP = {
    "frame-mint": dict(name="Мятная рамка", kind="frame", price=30),
    "frame-gold": dict(name="Золотая рамка", kind="frame", price=100),
    "back-sky": dict(name="Небесный фон", kind="back", price=60),
    "back-night": dict(name="Ночной фон", kind="back", price=120),
}
MOSCOW = timezone(timedelta(hours=3))

def earned(attempts, tasks):
    """Очки за первое верное решение вопроса. После ошибки подсказка раскрывает
    ход решения, поэтому даётся половина. Одинаковый текст вопроса считается раз."""
    total, failed, paid = 0, set(), set()
    for attempt in attempts:
        task = tasks.get(attempt["task"])
        if not task:
            continue
        key = " ".join(task["question"].casefold().split())
        if not attempt["correct"]:
            failed.add(key)
        elif key not in paid:
            paid.add(key)
            points = POINTS.get(task.get("level"), 10)  # у учебного набора уровня нет
            total += points // 2 if key in failed else points
    return total

def analysis(attempts, tasks):
    topics, days = {}, {}
    for attempt in attempts:
        task = tasks.get(attempt["task"])
        if not task:
            continue
        name = f'{task["exam"]} · {task["subject"]} · {task["topic"]}'
        day = datetime.fromtimestamp(attempt["time"], MOSCOW).strftime("%Y-%m-%d")
        for group, key in ((topics, name), (days, day)):
            row = group.setdefault(key, dict(name=key, total=0, wrong=0))
            row["total"] += 1
            row["wrong"] += not attempt["correct"]
    for row in topics.values():
        if row["total"] < 3:
            row["verdict"] = "мало данных для вывода"
        elif row["wrong"] / row["total"] >= 0.4:
            row["verdict"] = "стоит повторить"
        else:
            row["verdict"] = "получается неплохо"
    return dict(topics=sorted(topics.values(), key=lambda r: -r["wrong"]),
                days=[days[d] for d in sorted(days)][-14:])

def view(profile, tasks):
    owned = profile.get("owned", [])
    total = earned(profile["attempts"], tasks)
    return dict(earned=total, balance=total - sum(SHOP[i]["price"] for i in owned),
                owned=owned, equipped=profile.get("equipped", {}),
                nickname=profile.get("nickname", ""), shop=SHOP,
                **analysis(profile["attempts"], tasks))

def change(body, profile, tasks):
    """Покупка, выбор оформления или смена имени."""
    if "nickname" in body:
        profile["nickname"] = str(body["nickname"]).strip()[:30]
    item = body.get("item")
    if item is not None:
        if not isinstance(item, str) or item not in SHOP:
            raise Problem("Такого оформления нет.", 404)
        owned = profile.setdefault("owned", [])
        if item not in owned:
            if view(profile, tasks)["balance"] < SHOP[item]["price"]:
                raise Problem("Не хватает очков.", 409)
            owned.append(item)
        profile.setdefault("equipped", {})[SHOP[item]["kind"]] = item
    return view(profile, tasks)
