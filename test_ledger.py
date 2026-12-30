import copy

import ledger

pay = [{"id": "1", "who": "Obchod Lípa", "card": True}, {"id": "2", "who": "OBCHOD LÍPA", "card": True}, {"id": "3", "who": "Bořek", "card": False}, {"id": "4", "who": "Bořek", "card": False}]
s = copy.deepcopy(ledger.EMPTY)


def do(**change):
    global s
    new = copy.deepcopy(s)
    ledger.apply(new, change, pay)
    s = new


def refused(**change):
    before = copy.deepcopy(s)
    try:
        do(**change)
    except (ValueError, KeyError, TypeError):
        assert s == before
        return
    raise AssertionError(change)


names = lambda: [(c["name"], c["limit"]) for c in s["categories"]]
do(op="set", budget=30000, categories=[{"name": "Domácnost", "limit": 15000}, {"name": "Jídlo", "limit": 8000}])
do(op="add_category", name="Kafe", limit=500)
assert names() == [("Domácnost", 1500000), ("Jídlo", 800000), ("Kafe", 50000)] and [c["id"] for c in s["categories"]] == ["c1", "c2", "c3"]
assert [c["color"] for c in s["categories"]] == list(ledger.COLORS[:3])
refused(op="add_category", name="jídlo", limit=1)
refused(op="add_category", name="Nepočítá se", limit=1)
refused(op="add_category", name="Bez limitu")
refused(op="edit_category", category="Jídlo", limit=-5)
refused(op="edit_category", category="Nepočítá se", limit=5)
refused(op="set", budget="1", categories=[])
refused(op="set", categories=[{"id": "c99", "name": "x", "limit": 1}])

do(op="move", payments=["1"], category="jídlo", scope="one")
assert s["sorted"] == {"1": "c2"} and s["shops"] == {}
do(op="move", payments=["1"], category="Kafe")  # the next ones too, the earlier ones stay
assert s["sorted"] == {"1": "c3"} and s["shops"] == {"obchod lípa": "c3"}
do(op="move", payments=["1"], category="Jídlo", scope="all")
assert s["sorted"] == {"1": "c2", "2": "c2"}
do(op="move", payments=["3"], category="Nepočítá se", scope="all")  # a person's other transfers stay where they are
assert s["sorted"]["3"] == "skip" and "4" not in s["sorted"] and "bořek" not in s["shops"]
refused(op="move", payments=["9"], category="Jídlo")
refused(op="move", payments=["1"], category="Auto")

do(op="edit_category", category="Jídlo", name="Potraviny")  # payments follow a renamed category
s["sorted"]["4"] = "?"
do(op="set", categories=[{"id": "c2", "name": "Kafe", "limit": 100}, {"id": "c3", "name": "Potraviny", "limit": 200}])  # names may swap
assert names() == [("Kafe", 10000), ("Potraviny", 20000)] and s["budget"] == 3000000 and "4" not in s["sorted"]
do(op="delete_category", category="Kafe")
assert s["sorted"] == {"3": "skip"} and s["shops"] == {}
do(op="add_category", name="Nová", limit=0)
assert s["categories"][-1]["id"] == "c4" and s["categories"][-1]["color"] == ledger.COLORS[0]
for i in range(6):
    do(op="add_category", name=f"k{i}", limit=1)
refused(op="add_category", name="devátá", limit=1)
# A month keeps the limits it had; later changes and new categories do not rewrite it.
s = copy.deepcopy(ledger.EMPTY)
assert ledger.plan_of(s, "2026-11") is s
do(op="set", budget=100, categories=[{"name": "A", "limit": 50}])
ledger.remember(s, "2026-10")
do(op="edit_category", category="A", limit=70)
do(op="add_category", name="B", limit=5)
do(op="plan", budget=200)
ledger.remember(s, "2026-12")
seen = lambda m: (lambda p: (p["budget"], [c["limit"] for c in p["categories"]]))(ledger.plan_of(s, m))
assert seen("2026-09") == seen("2026-10") == seen("2026-11") == (10000, [5000, 500]) and seen("2026-12") == seen("2027-02") == (20000, [7000, 500])
do(op="plan", reset=25)
ledger.remember(s, "2026-11")  # a later payday can move today back to a month that began earlier
assert s["reset"] == 25 and list(s["months"]) == ["2026-10", "2026-11"]
for bad in (0, 32, "5", 1.5, True):
    refused(op="plan", reset=bad)

# The whole budget is always divided: what was just set stays, the others share the rest.
s = copy.deepcopy(ledger.EMPTY)


def limits(**change):
    global s
    old = copy.deepcopy(s)
    if change:
        do(**change)
    ledger.spread(s, old)
    return [c["limit"] // 100 for c in s["categories"]]


rows = lambda *sizes: [{**({"id": s["categories"][i]["id"]} if i < len(s["categories"]) else {}), "name": "abcdef"[i], "limit": v} for i, v in enumerate(sizes)]
assert limits(op="set", categories=rows(3500, 2750, 1500)) == [3500, 2750, 1500], "no budget, nothing to divide"
assert limits(op="plan", budget=31000) == [14000, 11000, 6000]
assert limits(op="set", budget=31000, categories=rows(14000, 11000, 11000)) == [11200, 8800, 11000]
assert limits(op="add_category", name="d", limit=1000) == [10900, 8500, 10600, 1000]
assert limits(op="edit_category", category="d", limit=40000) == [4800, 3800, 4700, 17700], "more than the budget: everything shrinks"
assert sum(limits(op="delete_category", category="d")) == 31000 and sum(limits(op="plan", budget=20050)) == 20050
assert limits(op="set", categories=rows(0, 0, 0)) == [0, 0, 0] and limits() == [0, 0, 0]
print("ledger ok")
