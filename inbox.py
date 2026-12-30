"""Reads a mailbox over IMAP. The same file is in calendar-chat and finance."""
import imaplib
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

SERVERS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "seznam.cz": "imap.seznam.cz", "email.cz": "imap.seznam.cz",
           "post.cz": "imap.seznam.cz", "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com", "centrum.cz": "imap.centrum.cz"}


class Cells(HTMLParser):
    """One line per table cell or paragraph; a <br> inside a cell is only a space."""
    def __init__(self):
        super().__init__()
        self.out, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in ("style", "script", "title")
        self.out.append(" " if tag in ("br", "span", "b", "strong", "a", "font", "img") else "\n")

    def handle_endtag(self, tag):
        self.hidden -= tag in ("style", "script", "title") and self.hidden > 0
        self.out.append("" if tag in ("span", "b", "strong", "a", "font") else "\n")

    def handle_data(self, data):
        if not self.hidden:
            self.out.append(re.sub(r"\s+", " ", data))


def lines(text):
    return [line for line in (" ".join(raw.split()) for raw in text.split("\n")) if line]


def body(message):
    part = message.get_body(("html", "plain"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_subtype() == "html":
        cells = Cells()
        cells.feed(text)
        cells.close()
        text = "".join(cells.out)
    return "\n".join(lines(text))


def sent(message):
    try:
        when = parsedate_to_datetime(str(message["Date"]))
    except ValueError:  # one odd e-mail must not stop the ones after it
        when = datetime.now()
    return when.astimezone().isoformat(timespec="minutes")


def login(address, password, server):
    """An open mailbox; imaplib.IMAP4.error if the server refuses the password."""
    box = imaplib.IMAP4_SSL(server, timeout=20)
    try:
        box.login(address, password)
    except BaseException:
        box.shutdown()
        raise
    return box
