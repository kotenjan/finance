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
