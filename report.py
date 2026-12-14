"""Render a self-contained status page from explicitly public measurements."""

import html
import json
import math
import time
from pathlib import Path
from string import Template

HISTORY = Path("history/history.json")
PAGE = Path("public/index.html")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True))
    tmp.replace(path)


def write_page(title, days, now, cards, synthetic=False):
    template = Path(__file__).with_name("report.html").read_text()
    view = {"Days": days, "At": now, "Cards": cards, "Demo": synthetic}
    # Never allow an untrusted card name to terminate the inline script.
    serialized = json.dumps(view, separators=(",", ":")).replace("<", "\\u003c")
    document = Template(template).substitute(
        title=html.escape(title),
        data=serialized,
        badge="Демонстрационные данные · " if synthetic else "",
    )
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(document)


def render(config, states, results):
    now = int(time.time())
    days = config["report"]["history_days"]
    old = json.loads(HISTORY.read_text()) if HISTORY.exists() else {}
    cards, history = [], {}
    for check in config["checks"]:
        if not check["public"]:
            continue
        uid = check["id"]
        state, result = states[uid], results[uid]
        previous = old.get(uid, {})
        points = []
        if previous.get("key") == state["key"]:
            points = [p for p in previous["points"] if p[0] >= now - 86400 * days]
        # UTC timestamp, elapsed ms, success bit, incident start (zero if closed).
        points.append([result["at"], result["ms"], int(result["ok"]), state["since"]])
        history[uid] = {"key": state["key"], "points": points}
        cards.append({"Name": check["name"], "Kind": check["type"], "Points": points})
    save(HISTORY, history)
    write_page(config["report"]["title"], days, now, cards)


def demo():
    now = int(time.time()) // 300 * 300
    cards = []
    for i, name in enumerate(("Витрина магазина", "Приём заказов", "Каталог товаров")):
        points = []
        since = 0
        for j in reversed(range(90 * 288)):
            if j > 288 and j % 12:
                continue
            at = now - j * 300
            ms = int(
                86 + 35 * i + 21 * math.sin(j / 13) + 12 * math.cos(j / 4) + j * 13 % 19
            )
            if j % 67 < 3:
                ms += 80
            failed = (i == 1 and j <= 4) or (j > 1440 and j % (4200 + i * 1236) < 24)
            since = (since or at) if failed else 0
            points.append([at, 0 if failed else ms, int(not failed), since])
        cards.append(
            {"Name": name, "Kind": "tcp" if i == 1 else "http", "Points": points}
        )
    write_page("Northwind", 90, now, cards, True)
