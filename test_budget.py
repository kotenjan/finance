from datetime import date

import budget


def month(limits, spent, day=15):
    plan = {"reset": 1, "budget": sum(limits.values()), "categories": [{"id": n, "name": n, "color": "", "limit": v} for n, v in limits.items()]}
    return budget.state(plan, [{"at": "2026-06-01T10:00", "amount": -v, "who": "", "category": n} for n, v in spent.items()], date(2026, 6, day))


get = lambda s, key: {c["name"]: c[key] for c in s["categories"]}
# C went 1000 over: the others pay by the size of their limits and the total holds.
s = month({"A": 3000, "B": 1000, "C": 2000}, {"C": 3000})
assert get(s, "limit") == {"A": 2250, "B": 750, "C": 2000} and s["limit"] == 6000 and s["missing"] == 0, get(s, "limit")
assert get(s, "status") == {"A": "ok", "B": "ok", "C": "over"} and get(s, "base") == {"A": 3000, "B": 1000, "C": 2000}
# B has only 100 left, so A carries the rest.
assert get(month({"A": 3000, "B": 1000, "C": 2000}, {"B": 900, "C": 3000}), "limit") == {"A": 2100, "B": 900, "C": 2000}
# Nobody can pay it all.
s = month({"A": 1000, "C": 2000}, {"C": 5000})
assert get(s, "limit") == {"A": 0, "C": 2000} and s["missing"] == 2000
# Half of the month, half of the limit; a refund gives money back.
s = month({"A": 3000}, {"A": 1501})
assert get(s, "now") == {"A": 1500} and get(s, "status") == {"A": "fast"} and get(month({"A": 3000}, {"A": -200}), "left") == {"A": 3200}
# Own transfers are not spending; a payment nobody has sorted is. In January the months before are last year's.
mixed = [("2027-01-02", -500, "A"), ("2027-01-03", -700, "skip"), ("2027-01-03", 9000, "skip"), ("2027-01-04", -50, None), ("2027-01-04", 80, None), ("2026-12-30", -300, "A")]
s = budget.state({"budget": 3000, "reset": 1, "categories": [{"id": "A", "name": "A", "color": "", "limit": 3000}]},
                 [{"at": f"{at}T10:00", "amount": n, "who": "", "category": c} for at, n, c in mixed], date(2027, 1, 10))
assert (s["spent"], len(s["rest"]), s["daily"][-1]) == (550, 4, 550) and s["categories"][0]["history"] == [{"month": "2026-12", "from": "2026-12-01", "spent": 300}], s
# A month from payday to payday, over the end of the year and with months that are too short.
assert [budget.month_of(date(*d), 10) for d in ((2026, 12, 9), (2026, 12, 10), (2027, 1, 9), (2027, 1, 10))] == ["2026-11", "2026-12", "2026-12", "2027-01"]
assert budget.span("2026-12", 10) == (date(2026, 12, 10), date(2027, 1, 9)) and budget.span("2026-12", 1) == (date(2026, 12, 1), date(2026, 12, 31))
assert budget.span("2027-01", 31) == (date(2027, 1, 31), date(2027, 2, 27)) and budget.span("2027-02", 31) == (date(2027, 2, 28), date(2027, 3, 30))
for reset in range(1, 32):  # every day belongs to exactly one month
    for n in range(800):
        d = date.fromordinal(date(2027, 1, 1).toordinal() + n)
        first, last = budget.span(budget.month_of(d, reset), reset)
        assert first <= d <= last, (reset, d)
at = [("2026-11-09", 1), ("2026-11-10", 20), ("2026-12-09", 300), ("2026-12-10", 4000), ("2027-01-02", 50000)]
s = budget.state({"budget": 90000, "reset": 10, "categories": [{"id": "A", "name": "A", "color": "", "limit": 90000}]},
                 [{"at": f"{d}T10:00", "amount": -n, "who": "", "category": "A"} for d, n in at], date(2027, 1, 3))
assert (s["month"], s["from"], s["to"], s["day"], s["days"], s["spent"]) == ("2026-12", "2026-12-10", "2027-01-09", 25, 31, 54000), s
assert s["daily"][0] == s["daily"][22] == 4000 and s["daily"][23] == 54000 and [h["spent"] for h in s["categories"][0]["history"]] == [1, 320]
print("budget ok")
