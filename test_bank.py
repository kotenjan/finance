from email.message import EmailMessage

import bank

ROWS = {
    "in": ("přišla platba", [("Kdy", "01. 06. 2026 10:00"), ("Komu", "123456789/9999<br>Demo"), ("Zaúčtováno", "+1 234,56 CZK"),
           ("Od koho", "987654321/9999<br>Obchod Demo"), ("VS", "1234567890"), ("Zpráva", "Vrácení peněz"), ("Zůstatek", "+99 999,99 CZK")]),
    "out": ("odešla platba", [("Kdy", "15. 09. 2026 08:30"), ("Od koho", "1234567890/9999"), ("Zaúčtováno", "-1 000,00&nbsp;CZK"),
            ("Druh", "Převod"), ("Komu", "9876543210/9999"), ("Zpráva", "dárek &amp; kytka")]),
    "card": ("odešla platba za nákup kartou", [("Kdy", "2026-10-20T12:00"), ("Zaúčtováno", "-1 234,56 CZK"), ("V cizí měně", "-49,99 EUR"), ("Kurz", "24,69"),
             ("Obchodník", "DEMO KNIHY; KOCOURKOV; CZE"), ("Zůstatek", "+98 765,43 CZK")]),
    "hold": ("blokujeme peníze za nákup", [("Kdy", "18. 10. 2026 12:00"), ("Karta", "123456XXXXXX7890"), ("Rezervováno", "-1 234,56 CZK"),
             ("Obchodník", "DEMO KNIHY KOCOURKOV CZ")]),
}


def mail(name, sender="Demo Banka <info@banka.example>"):
    said, rows = ROWS[name]
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"], m["Message-ID"] = sender, "Nová platba", "Mon, 01 Jun 2026 10:01:00 +0200", f"<{name}@banka.example>"
    cells = "".join(f"<tr><td><b>{a}</b></td>\n<td>{b}</td></tr>" for a, b in rows)
    m.set_content(f"<style>td{{x:y}}</style><p>Dobrý den,<br>právě <b>{said}</b>:</p><table>{cells}</table><p>Demo Banka</p>", subtype="html")
    return m


def read(name):
    return bank.parse(bank.body(mail(name)))


assert [bank.money(x) for x in ("1 234,56 Kč", "- 1.234.567,89 EUR")] == [(123456, "CZK"), (-123456789, "EUR")]
p = read("in")
assert (p["amount"], p["who"], p["account"], p["note"], p["vs"], p["balance"], p["at"]) == (
    123456, "Obchod Demo", "987654321/9999", "Vrácení peněz", "1234567890", 9999999, "2026-06-01T10:00"), p
p = read("out")
assert (p["amount"], p["who"], p["account"], p["note"], p["balance"], p["card"]) == (-100000, "dárek & kytka", "9876543210/9999", "dárek & kytka", None, False), p
p = read("card")
assert (p["amount"], p["who"], p["place"], p["original"], p["at"], p["card"]) == (-123456, "DEMO KNIHY", "KOCOURKOV, CZE", "-49,99 EUR", "2026-10-20T12:00", True), p
p = read("hold")
assert (p["amount"], p["who"], p["place"], p["at"], p["card"], p["held"]) == (-123456, "DEMO KNIHY", "KOCOURKOV", "2026-10-18T12:00", True, True), p

# A blocked payment and its booking are one payment; two purchases that only look alike stay two.
hold, booked = {"id": "h", **read("hold")}, {"id": "b", **read("card")}
got = bank.join([booked, hold])
assert len(got) == 1 and (got[0]["id"], got[0]["at"], got[0]["place"], got[0]["balance"]) == ("h", "2026-10-18T12:00", "KOCOURKOV, CZE", 9876543), got
assert [p["id"] for p in bank.join([hold, {**hold, "id": "h2", "at": "2026-10-19T08:00"}, booked])] == ["h", "h2"]
for other in ({"amount": -123457}, {"who": "JINY OBCHOD"}, {"at": "2026-10-18T03:00"}, {"at": "2026-11-20T03:00"}):
    assert len(bank.join([hold, {**booked, **other}])) == 2, other
# The bookings know where the merchant's name ends and the town begins.
town = {**hold, "who": "DEMO KNIHY HORNI", "place": "LHOTA"}
assert [(p["who"], p["place"]) for p in bank.join([{**booked, "amount": -1}, town]) if p["id"] == "h"] == [("DEMO KNIHY", "HORNI LHOTA")]

for bad in ("Dobrý den, měníme ceník", bank.body(mail("in")).replace("+1 234", "-1 234"), bank.body(mail("in")).replace("+1 234,56", "+1,234.56")):
    try:
        bank.parse(bad)
    except ValueError:
        continue
    raise AssertionError("read a mail it should refuse: " + bad[:60])


class Box:
    """A mailbox with an e-mail from somebody pretending to be the bank among the real ones."""
    mails = {3: mail("in"), 5: mail("card", "banka.example <podvod@example.com>"), 9: mail("card")}

    def select(self, name, readonly):
        assert readonly
        return "OK", [b"12"]

    def response(self, _):
        return "UIDVALIDITY", [b"7"]

    def uid(self, command, *args):
        if command == "SEARCH":
            first = int(args[1].split(":")[0])
            return "OK", [" ".join(str(u) for u in self.mails if u >= first or u == 9).encode()]
        return "OK", [(b"", self.mails[int(args[0])].as_bytes()), b")"]


got, seen, count = bank.fetch(Box(), (0, 0))
assert ([m["id"] for m in got], seen, count) == (["<in@banka.example>", "<card@banka.example>"], (7, 9), 12)
assert bank.parse(got[1]["text"])["who"] == "DEMO KNIHY"
assert bank.fetch(Box(), seen)[0] == [] and len(bank.fetch(Box(), (6, 9))[0]) == 2
print("ok")
