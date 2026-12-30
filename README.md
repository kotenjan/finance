# Finance

A monthly budget that fills itself in. The bank sends an e-mail about each payment, the app reads it, Claude puts it into one of your categories, and you see whether you are over or under the plan today. A web app made for the phone. The interface is in Czech.

![The month against the plan, and the detail of one category](screenshot.png)

*The pictures show made-up data.*

## What it does

- **The month at a glance:** what is spent, the plan up to today, and each category with its limit.
- **Limits that adapt.** When one category overspends, the others go down in proportion, so that the whole month still fits the budget. The limits always add up to the budget.
- **Your own categories.** Create them by hand or let Claude suggest limits from the earlier months.
- **Chat:** "move 500 from food to fun", "this shop always belongs to food", "how much did I spend on gifts?". With a button to undo.
- **Earlier months** by swiping. A month can start on your payday.
- **[iPhone widget](#the-iphone-widget)** with the categories and the plan.

## How it works

A Python program without any packages looks into a mailbox every minute. A plain parser reads the amount, the date and the merchant, never Claude. Claude (Claude Code without a screen, `claude -p`, without any tools) only chooses the category of merchants the app has not seen yet. A card payment that comes twice, first blocked and then booked, is counted once.

## What you need

- Python 3.12 or newer. The app needs no packages.
- [Claude Code](https://code.claude.com/docs) on the same computer, logged in with `claude auth login`. The app uses up the limits of your Claude plan.
- A bank that sends an e-mail about every payment, with the amount, the date and the merchant or the other account.
- A mailbox only for these e-mails, with IMAP and an app password. The big providers are known to the app; for others enter the IMAP server.

## Run it

```sh
git clone https://github.com/kotenjan/finance
cd finance
OWNER=me python3 app.py
```

The app then listens at `http://127.0.0.1:8769`, only for the computer it runs on, and **lets in only you.** Put a reverse proxy with HTTPS and a login in front of it. The proxy says in the header `Remote-User` who has logged in, and the app refuses everybody but `OWNER`. The proxy has to set this header itself and drop one that comes from outside.

## Connect your bank

**The repository knows only an invented bank.** Every bank words its e-mails in its own way, so tell the app how yours does it:

1. In your internet banking turn on e-mail alerts about all payments, by card and by transfer, from the lowest amount. Let them go to the new mailbox.
2. When the first ones come, copy their wording into the constants at the top of `bank.py`: the domain of the sender, the sentences that say whether money came or left, and the labels in front of the values. `test_bank.py` shows the e-mails that the present constants belong to.
3. Open the app and enter the address of the mailbox and its app password.

E-mails it cannot read are listed at the bottom of the app. The bank reports only new payments, so the history starts on that day.

## The iPhone widget

![The widget with made-up data](preview.png)

A widget for the Home Screen, small or medium, written in JavaScript for the app [Scriptable](https://scriptable.app).

It shows what is left of the monthly budget, in the medium size also the day of the month, and up to six categories; when there are more, those over the plan have priority. The bar is filled by what is spent, and the white mark shows where the plan is today. At the end of the row there is how far off the category is: `!` over the limit, `▲` more than planned by today, `✓` less.

A tap opens the app and ↻ loads the data again. There is nothing to set.

**Put it on the phone**

1. Open `/widget` of the app on the iPhone and tap **Zkopírovat skript**. The page puts the address of your app into the copy, in the file there is `https://your-app.example`. Copying needs HTTPS.
2. Make a new script in Scriptable and paste it there.
3. Add a Scriptable widget to the Home Screen, choose the script and set **When Interacting** to **Run Script**, so that ↻ works (Scriptable 1.8 or newer).

Scriptable cannot fill in a login page, so the proxy has to let the phone in without one.

**How the code works**

- `load()` asks the app for `/budget.json` and keeps the answer on the phone. When the app does not answer, the widget shows the last data and the word OFFLINE.
- `draw()` puts the widget together from the data.
- iOS runs the script again by itself, at the earliest after 15 minutes.

<details>
<summary><b>The code</b> (<a href="widget.js">widget.js</a>, 160 lines)</summary>

```js
// Finance pro Scriptable.
const BASE = "https://your-app.example"; // stránka /widget sem doplní svoji adresu
const OPEN = BASE; // co otevře klepnutí
const SMALL = config.widgetFamily === "small";
const TEXT = new Color("#f2f3f5"); // barvy jako na webu
const DIM = new Color("#989da8");
const RED = new Color("#ff7a70");
const AMBER = new Color("#fbb315");
const GREEN = new Color("#5fd08a");
const TRACK = new Color("#2b303a");
const BACK = new Color("#101216");

const NO_ANSWER = "Appka neodpovídá. Zkontroluj připojení.";

async function load() {
  const fm = FileManager.local();
  const cache = fm.joinPath(fm.cacheDirectory(), "finance.json");
  try {
    const request = new Request(BASE + "/budget.json");
    request.timeoutInterval = 10;
    const data = await request.loadJSON();
    if (!Array.isArray(data.categories)) throw new Error("unexpected answer");
    fm.writeString(cache, JSON.stringify(data));
    return data;
  } catch {
    return fm.fileExists(cache) ? {...JSON.parse(fm.readString(cache)), offline: true} : {problem: true};
  }
}

const number = n => Math.round(n / 100).toLocaleString("cs-CZ");
const kc = n => number(n) + " Kč";

// Znak i barva říkají totéž, takže to jde číst i bez barev.
function status(c) {
  if (c.status === "over") return ["! +" + number(c.spent - c.limit), RED];
  if (c.status === "fast") return ["▲ +" + number(c.spent - c.now), AMBER];
  return ["✓ −" + number(c.now - c.spent), GREEN];
}

function add(stack, string, font, color) {
  const text = stack.addText(string);
  text.font = font;
  text.textColor = color;
  text.lineLimit = 1;
  text.minimumScaleFactor = 0.7;
  return text;
}

function slot(row, width, right) {
  const cell = row.addStack();
  cell.size = new Size(width, 0);
  cell.centerAlignContent();
  if (right) cell.addSpacer();
  return cell;
}

function piece(stack, width, height, color) {
  if (width < 0.5) return;
  const part = stack.addStack();
  part.size = new Size(width, height);
  if (color) part.backgroundColor = color;
  else part.addSpacer();
}

// Útrata barvou kategorie, bílá čárka je dnešek podle plánu.
function meter(row, c, width) {
  const height = 8, top = Math.max(c.limit, c.spent, 1);
  const fill = Math.max(0, c.spent) / top * width, mark = Math.min(width - 2, c.now / top * width), color = new Color(c.color);
  const bar = row.addStack();
  bar.size = new Size(width, height);
  bar.cornerRadius = 4;
  bar.backgroundColor = TRACK;
  piece(bar, Math.min(fill, mark), height, color);
  piece(bar, mark - fill, height);
  piece(bar, 2, height, TEXT);
  piece(bar, fill - mark - 2, height, color);
  piece(bar, width - Math.max(fill, mark + 2), height); // ne addSpacer(): ten má nejmenší šířku a plný pruh by odtlačil od konce
}

// Klepnutí spustí skript znovu přímo ve widgetu (Scriptable 1.8, When Interacting = Run Script).
function addRefresh(row) {
  if (typeof row.setAction !== "function") return;
  const button = row.addStack();
  button.size = new Size(SMALL ? 34 : 48, 24);
  button.cornerRadius = 12;
  button.backgroundColor = new Color("#262a32");
  button.centerAlignContent();
  button.setAction("Obnovit", {id: "refresh"});
  button.addSpacer();
  add(button, "↻", Font.semiboldSystemFont(16), TEXT);
  button.addSpacer();
}

function header(widget, data, label, value) {
  const row = widget.addStack();
  row.centerAlignContent();
  if (!SMALL) {
    add(row, label, Font.mediumSystemFont(11), DIM);
    row.addSpacer(6);
  }
  add(row, value, Font.boldSystemFont(SMALL ? 15 : 17), TEXT);
  row.addSpacer();
  const note = data.offline ? "OFFLINE" : SMALL ? "" : data.day + "/" + data.days;
  if (note) add(row, note, Font.mediumSystemFont(SMALL ? 8 : 10), data.offline ? RED : DIM);
  row.addSpacer(SMALL ? 3 : 8);
  addRefresh(row);
  widget.addSpacer(4);
}

// Víc než 6 kategorií se nevejde, proto přednost mají ty, které jsou nejvíc mimo plán.
function visible(data) {
  const rank = {over: 0, fast: 1, ok: 2};
  const best = [...data.categories].sort((a, b) => rank[a.status] - rank[b.status]).slice(0, 6);
  return data.categories.filter(c => best.includes(c));
}

function rows(widget, data, draw) {
  const list = visible(data);
  for (const c of list) {
    const row = widget.addStack();
    row.size = new Size(SMALL ? 138 : 318, Math.min(20, 112 / list.length));
    row.centerAlignContent();
    draw(row, c);
  }
}

const NAME = Font.semiboldSystemFont(SMALL ? 10 : 12);

function drawStrips(widget, data) {
  header(widget, data, "Zbývá", kc(data.limit - data.spent));
  rows(widget, data, (row, c) => {
    add(slot(row, SMALL ? 54 : 74), c.name, NAME, TEXT);
    meter(row, c, SMALL ? 40 : 166);
    row.addSpacer();
    const [text, color] = status(c);
    add(slot(row, SMALL ? 42 : 72, true), text, Font.semiboldSystemFont(SMALL ? 9 : 11), color);
  });
}

function draw(data) {
  const widget = new ListWidget();
  widget.backgroundColor = BACK;
  widget.setPadding(9, 10, 7, 10);
  widget.url = OPEN;
  widget.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000);
  const empty = !data.problem && !data.categories.length;
  const message = data.problem || empty && data.offline ? NO_ANSWER : empty ? "Nejdřív si v appce založ kategorie." : null;
  if (message) {
    add(widget, message, Font.systemFont(11), DIM).lineLimit = 4;
    widget.addSpacer();
    addRefresh(widget.addStack());
  } else drawStrips(widget, data);
  widget.addSpacer();
  return widget;
}

const widget = draw(await load());
if (config.runsInWidget) Script.setWidget(widget);
else await widget.presentMedium();
Script.complete();
```

</details>

## Settings

| Variable | Meaning |
|---|---|
| `OWNER` | Your user name, as the proxy sends it. |
| `USER_HEADER` | Optional: another name of the header, `Remote-User` when left out. |

## Privacy

- The mailbox is opened read-only.
- To sort payments, Claude gets the merchant, the place, the kind and the note, **without amounts and account numbers**.
- When you write in the chat, Claude also gets the amounts of this and the last month, because it could not answer without them.
- The bank is recognised by the sender's address, which can be forged. Use a mailbox nobody else knows about.
- Next to the app: `finance.db` (texts of the bank's e-mails), `plan.json`, `chat.json` (the last 200 messages) and `login.json` (the app password, readable only by the user the app runs as). Git ignores all of them.

## Tests

```sh
for t in test_*.py; do python3 "$t" || break; done
```

They need no network, no Claude and no account.

## Sister apps

[calendar-chat](https://github.com/kotenjan/calendar-chat) · [todo](https://github.com/kotenjan/todo) · [finance](https://github.com/kotenjan/finance) · [recipes](https://github.com/kotenjan/recipes) · [rohlik](https://github.com/kotenjan/rohlik) · [terminal](https://github.com/kotenjan/terminal)
