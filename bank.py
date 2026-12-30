"""The bank's e-mails about payments: reads them over IMAP and turns them into payments. The wording below is of an invented bank, put that of yours there."""
import email
import email.policy
import re
from datetime import datetime, timedelta
from email.utils import parseaddr

from inbox import body, sent

SENDER = "banka.example"  # domain of the bank's e-mails
SAID = {"právě přišla": "in", "právě odešla": "out", "právě blokujeme": "held"}  # words of the sentence that says what happened; held: a card payment that is not booked yet
CARD = "nákup kartou"  # a phrase that only card payments have, for e-mails without the label of the card
LABELS = {  # label of a value -> what it means. Of more labels with one meaning the upper one counts; None: not needed, but never taken for a value
    "Kdy": "at", "Zaúčtováno": "amount", "Rezervováno": "held", "V cizí měně": "original", "Kurz": None, "Od koho": "from", "Komu": "to", "Karta": "card",
    "Obchodník": "details", "Druh": "kind", "VS": "vs", "Zpráva": "note", "Zůstatek": "balance"}


def money(text):
    """'-1 234,56 CZK' as (-123456, 'CZK'): whole hundredths, because floats do not add up."""
    m = re.fullmatch(r"([+-]?) ?(\d{1,3}(?:[. ]?\d{3})*),(\d\d) ([A-Z]{3}|Kč)", text)
    if not m:
        raise ValueError(f"amount {text!r}")
    sign, whole, cents, currency = m.groups()
    return int(re.sub(r"\D", "", whole) + cents) * (-1 if sign == "-" else 1), currency.replace("Kč", "CZK")


def moment(text):
    if m := re.match(r"(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})(?: (\d{1,2}):(\d\d))?", text):
        day, month, year, hour, minute = (int(x or 0) for x in m.groups())
        return datetime(year, month, day, hour, minute).isoformat(timespec="minutes")
    if m := re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", text):
        return datetime.fromisoformat(m[0]).isoformat(timespec="minutes")
    raise ValueError(f"date {text!r}")


def parse(text):
    """The payment in an e-mail's text. ValueError if it is not one or it does not hold together."""
    values, label = {}, None
    for line in text.split("\n"):
        if line.rstrip(":") in LABELS:
            label = line.rstrip(":")
        elif label:
            values.setdefault(label, line)  # the first one counts, so a payer's message cannot replace the amount
            label = None
    found = {}
    for label, role in LABELS.items():
        if values.get(label):
            found.setdefault(role, values[label])
    said = re.search("|".join(map(re.escape, SAID)), text)
    way = said and SAID[said[0]]
    held = "held" in found  # comes at once, the booking follows in another e-mail
    figure = found.get("held" if held else "amount")
    if not way or not figure or held != (way == "held"):
        raise ValueError("not a payment")
    amount, currency = money(figure)
    incoming = figure[0] == "+" if held else way == "in"
    if figure[0] not in "+-":
        amount = amount if incoming else -amount
    if (amount > 0) != incoming:
        raise ValueError("direction and amount disagree")
    card = CARD in text or "card" in found
    other = re.fullmatch(r"([\d-]+/\d{4})? ?(.*)", found.get("from" if incoming else "to", ""))
    details = [x.strip() for x in found.get("details", "").split(";") if x.strip()]
    if held and details:  # "SHOP.CZ KOCOURKOV CZ"; shortcut: takes the last word for the town, join() corrects it once the shop has a booking
        details = re.sub(r"( [A-Z]{2})+$", "", details[0]).rsplit(" ", 1)
    note = found.get("note", "")
    kind = found.get("kind") or ("Příchozí platba" if incoming else "Odchozí platba")
    balance = found.get("balance")
    return {"at": moment(found.get("at", "")), "amount": amount, "currency": currency, "card": card, "held": held, "kind": kind,
            "who": (details[0] if card and details else other[2]) or note or kind,
            "place": ", ".join(details[1:]) if card else "", "account": other[1] or "",
            "note": note if card or not details else note or "; ".join(details),
            "vs": found.get("vs", ""), "original": found.get("original", ""),
            "balance": money(balance)[0] if balance else None}


def join(payments):
    """Makes one payment of the two e-mails about it, the blocked amount and the booking. Each booking is used once, so two alike purchases stay two."""
    booked = sorted((p for p in payments if p["card"] and not p["held"]), key=lambda p: p["at"])
    shops = sorted({p["who"] for p in booked}, key=len, reverse=True)
    holds, used = [], set()
    for hold in sorted((p for p in payments if p["held"]), key=lambda p: p["at"]):
        text = f"{hold['who']} {hold['place']}".strip()
        if who := next((s for s in shops if f"{text} ".casefold().startswith(f"{s} ".casefold())), None):
            hold = {**hold, "who": who, "place": text[len(who):].strip()}
        # shortcut: a booking with another amount (foreign currency, fuel) stays separate, loosen this when real e-mails show how they differ
        booking = next((b for b in booked if b["id"] not in used and (b["who"], b["amount"]) == (hold["who"], hold["amount"])
                        and timedelta(0) <= datetime.fromisoformat(b["at"]) - datetime.fromisoformat(hold["at"]) <= timedelta(days=14)), None)
        if booking:
            used.add(booking["id"])
            hold = {**booking, "id": hold["id"], "at": hold["at"]}  # keeps its category and the day of the purchase
        holds.append(hold)
    return [p for p in payments if not p["held"] and p["id"] not in used] + holds


def fetch(box, seen):
    """What came from the bank after seen (validity, uid): (mails, new seen, number of all e-mails in the inbox)."""
    ok, count = box.select("INBOX", readonly=True)  # read-only: nothing gets marked as read or deleted
    if ok != "OK":
        raise OSError("inbox cannot be opened")
    validity = int(box.response("UIDVALIDITY")[1][0])
    last = seen[1] if seen[0] == validity else 0
    ok, found = box.uid("SEARCH", "UID", f"{last + 1}:*", "FROM", SENDER)
    if ok != "OK":
        raise OSError("search failed")
    mails = []
    for uid in (int(x) for x in (found[0] or b"").split()):
        if uid <= last:  # "n:*" always includes the newest one
            continue
        ok, data = box.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if ok != "OK" or not data or not isinstance(data[0], tuple):
            raise OSError("an e-mail cannot be read")
        message = email.message_from_bytes(data[0][1], policy=email.policy.default)
        sender = parseaddr(str(message["From"]))[1].lower()
        if sender.endswith(("@" + SENDER, "." + SENDER)):
            mails.append({"id": str(message["Message-ID"] or f"{validity}/{uid}").strip(), "uid": uid,
                          "at": sent(message),
                          "subject": str(message["Subject"] or ""), "text": body(message),
                          "auth": str(message["Authentication-Results"] or "")[:2000]})
        last = max(last, uid)
    return mails, (validity, last), int(count[0])
