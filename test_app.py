import imaplib
import json
import os
import tempfile
from datetime import date
from pathlib import Path

os.environ.setdefault("OWNER", "x")
import app
import test_bank

folder = Path(tempfile.mkdtemp())
app.STORE, app.LOGIN, app.PLAN = folder / "f.db", folder / "login.json", folder / "plan.json"
app.data = app.copy.deepcopy(app.ledger.EMPTY)  # where the app is in use, the real plan is already loaded
box = test_bank.Box()
for _ in range(3):  # reading again adds nothing
    app.collect(box, "a@example.com")
assert sorted(p["who"] for p in app.read_payments()[0]) == ["DEMO KNIHY", "Obchod Demo"] and app.view()["inbox"] == 12 and not app.view()["connected"]
app.collect(box, "b@example.com")  # another mailbox starts from the beginning, the same e-mails are not doubled
assert len(app.read_payments()[0]) == 2

# Sorting: Claude is asked once, without amounts and account numbers, and never about a merchant it knows.
asked, answers = [], []
app.run_claude = lambda system, schema, prompt: (asked.append(prompt), answers.pop(0) if answers else None)[1]
month = lambda: app.current(date(2026, 10, 25))[3]
app.sort_new()
assert not asked, "no categories, nothing to ask"
app.change_all([{"op": "set", "budget": 10000, "categories": [{"name": "Práce", "limit": 5000}, {"name": "Jídlo", "limit": 4000}]}], [])
try:
    app.sort_new()
    raise AssertionError("a silent Claude has to be reported")
except RuntimeError:
    assert app.data["sorted"] == {}
assert month()["spent"] == 123456 and month()["rest"][0]["category"] is None  # not sorted yet, but spent
answers.append({"sorted": [{"n": n, "category": {"DEMO KNIHY": "práce"}.get(p["who"], "blbost")} for n, p in enumerate(asked[-1]["payments"])]})
app.sort_new()
app.sort_new()
assert len(asked) == 2 and "1234" not in str(asked) and "/9999" not in str(asked), asked
assert app.data["sorted"] == {"<card@banka.example>": "c1", "<in@banka.example>": "?"} and app.data["shops"] == {"demo knihy": "c1"}
assert month()["categories"][0]["spent"] == 123456 and json.loads(app.PLAN.read_text()) == app.data
with app.db() as con, con:
    con.execute("INSERT INTO mail SELECT 'second', at, subject, text, auth FROM mail WHERE id = '<card@banka.example>'")
app.sort_new()
assert len(asked) == 2 and app.data["sorted"]["second"] == "c1"

# Chat: short ids lead back to the right payment, a wrong change is counted, undo returns the categories but keeps later sorting.
real = app.date


class October(date):
    today = classmethod(lambda cls: cls(2026, 10, 25))


app.date = October
with app.db() as con, con:
    con.execute("INSERT INTO mail SELECT 'third', at, subject, replace(text, 'DEMO KNIHY', 'NOVY OBCHOD'), auth FROM mail WHERE id = '<card@banka.example>'")
answers.append({"sorted": [{"n": 0, "category": "Jídlo"}]})
answers.append({"reply": "Dobře.", "changes": []})
assert app.ask("odhadni limity")["ok"] and app.data["sorted"]["third"] == "c2" and [p["category"] for p in asked[-1]["payments"] if p["who"] == "NOVY OBCHOD"] == ["Jídlo"], "sorted before the chat sees it"
with app.db() as con, con:
    con.execute("DELETE FROM mail WHERE id = 'third'")
answers.append({"reply": "Přesunuto.", "changes": [{"op": "move", "payments": ["p0"], "category": "Jídlo", "scope": "one"}, {"op": "delete_category", "category": "Auto"}]})
out = app.ask("ten první do jídla")
assert out == {"ok": True, "reply": "Přesunuto. (Nepovedlo se změn: 1.)", "made": 1} and sorted(c["spent"] for c in month()["categories"]) == [123456, 123456]
assert len(asked[-1]["payments"]) == 2 and asked[-1]["payments"][0]["amount"] == -1234.56 and "/9999" not in str(asked[-1])
assert not app.ask("ticho")["ok"]
app.change_all([{"op": "delete_category", "category": "Jídlo"}], [])
app.place({"new": [{"id": "new", "card": False, "who": "x"}]}, {"new": "c1"})
assert app.take_back() and len(app.data["categories"]) == 2 and app.data["sorted"]["new"] == "c1"
# An earlier month shows its own payments and the plan of that time; the chat knows which month is open.
with app.db() as con, con:
    con.execute("INSERT INTO mail SELECT 'old', at, subject, replace(text, '2026', '2025'), auth FROM mail WHERE id = '<card@banka.example>'")
now, old = app.view(), app.view("2025-10")
assert (now["month"], now["first_month"], now["this_month"]) == ("2026-10", "2025-10", "2026-10") and (old["month"], old["day"], old["spent"]) == ("2025-10", 31, 123456), old["month"]
assert app.view("2027-05")["month"] == "2026-10"
app.ask("co tu mám", "2025-10")
assert asked[-1]["viewing"] == "2025-10" and len(asked[-1]["payments"]) == 3 and "2026-10" in app.data["months"]
app.change_all([{"op": "plan", "reset": 26}], [])
now = app.view()
assert (now["month"], now["this_month"], now["from"], now["to"], now["day"], now["spent"]) == ("2026-09", "2026-09", "2026-09-26", "2026-10-25", 30, 123456 * 2), now
assert app.view("2025-09")["spent"] == 123456 and app.view("2025-09")["to"] == "2025-10-25"
app.take_back()
assert app.view()["month"] == "2026-10"
app.date = real


class Fake:
    def logout(self):
        pass


def login(address, password, server):
    tried.append((password, server))
    if password == "bad":
        raise imaplib.IMAP4.error("no")
    return Fake()


tried, app.inbox.login = [], login
assert "odmítla" in app.connect({"address": "a@gmail.com", "password": "bad"}) and not app.LOGIN.exists()
assert "IMAP server" in app.connect({"address": "a@firma.cz", "password": "x"}) and "Outlook" in app.connect({"address": "a@outlook.cz", "password": "x"})
assert app.connect({"address": "a@gmail.com", "password": "abcd efgh"}) is None and tried[-1] == ("abcdefgh", "imap.gmail.com")
assert app.LOGIN.stat().st_mode & 0o777 == 0o600 and app.changed.is_set()
assert (app.HERE / "widget.js").read_text(encoding="utf-8").strip() in (app.HERE / "README.md").read_text(encoding="utf-8"), "the README shows the widget as it is"
print("app ok")
