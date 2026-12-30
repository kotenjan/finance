"""The monthly plan: how much each category may still spend, and who pays when one of them overspends. All money in hundredths."""
from calendar import monthrange
from datetime import date, timedelta


def cuts(rooms, limits, need):
    """Takes need from the categories in proportion to their limits, never more than the room each has left."""
    cut = dict.fromkeys(rooms, 0)
    open_ = {c for c in rooms if rooms[c] > 0}
    while need > 0 and open_:
        total = sum(limits[c] for c in open_)
        full = {c for c in open_ if need * limits[c] >= rooms[c] * total}
        if not full:
            done = part = 0
            for c in sorted(open_):  # rounding the running sum keeps the total exact
                part += need * limits[c]
                cut[c] = part // total - done
                done += cut[c]
            return cut, 0
        for c in full:
            cut[c] = rooms[c]
            need -= rooms[c]
        open_ -= full
    return cut, need


def first_day(year, month, reset):
    """The day a month of the plan begins; a month that is too short begins on its last day. month may run over the year."""
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, min(reset, monthrange(year, month)[1]))


def month_of(day, reset):
    """Months of the plan are named by the calendar month they begin in: with payday on the 10th, 2026-12 is 10 Dec to 9 Jan."""
    first = first_day(day.year, day.month, reset)
    return f"{first if day >= first else first_day(day.year, day.month - 1, reset):%Y-%m}"


def span(month, reset):
    year, number = map(int, month.split("-"))
    return first_day(year, number, reset), first_day(year, number + 1, reset) - timedelta(days=1)


def paid(payment):
    return date.fromisoformat(payment["at"][:10])


def running(payments, first, day):
    return [-sum(p["amount"] for p in payments if (paid(p) - first).days < d) for d in range(1, day + 1)]


def state(plan, payments, today):
    """plan: budget (0 when not filled in; otherwise the limits add up to it, see ledger.spread), reset (the day of the month it starts again),
    categories (id, name, color, limit). payments: every one so far, each with the id of its category,
    "skip" (not spending: income, own transfers, investing) or None when nobody has sorted it yet."""
    reset = plan["reset"]
    month = month_of(today, reset)
    first, last = span(month, reset)
    days, day = (last - first).days + 1, (today - first).days + 1
    before = [(month_of(paid(p), reset), p) for p in payments if paid(p) < first]
    payments = sorted((p for p in payments if first <= paid(p) <= last), key=lambda p: p["at"], reverse=True)
    months = [f"{first_day(first.year, first.month - back, 1):%Y-%m}" for back in range(5, 0, -1)]
    months = [m for m in months if any(when <= m for when, _ in before)]
    base = {c["id"]: c["limit"] for c in plan["categories"]}
    spent = {key: -sum(p["amount"] for p in payments if p["category"] == key) for key in base}  # a refund lowers it
    over = {key: max(0, spent[key] - base[key]) for key in base}
    rooms = {key: max(0, base[key] - spent[key]) for key in base}
    cut, missing = cuts(rooms, base, sum(over.values()))
    out = []
    for c in plan["categories"]:
        key = c["id"]
        limit = base[key] - cut.get(key, 0)
        now = limit * day // days
        mine = [p for p in payments if p["category"] == key]
        out.append({**c, "base": base[key], "limit": limit, "spent": spent[key], "now": now, "left": limit - spent[key],
                    "status": "over" if spent[key] > limit else "fast" if spent[key] > now else "ok",
                    "daily": running(mine, first, day),
                    "history": [{"month": m, "from": span(m, reset)[0].isoformat(), "spent": -sum(p["amount"] for when, p in before if p["category"] == key and when == m)} for m in months],
                    "payments": mine})
    rest = [p for p in payments if p["category"] not in base]
    unsorted = [p for p in rest if p["category"] is None and p["amount"] < 0]  # money that is gone, wherever it belongs
    return {"month": month, "from": first.isoformat(), "to": last.isoformat(), "reset": reset, "day": day, "days": days, "budget": plan["budget"],
            "missing": missing, "limit": sum(base.values()), "spent": sum(spent.values()) - sum(p["amount"] for p in unsorted),
            "daily": running([p for c in out for p in c["payments"]] + unsorted, first, day), "categories": out, "rest": rest}
