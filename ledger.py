"""What the user decided: the monthly budget, categories with limits, and where each payment belongs."""

COLORS = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263")  # this order keeps neighbours apart for the colour-blind
SPECIAL = {"skip": "Nepočítá se"}
UNKNOWN = "?"  # Claude did not know; asked again only after the categories change
# sorted: payment id -> category id. shops: card merchant -> category id for its next payments. months: the plan as it was in each month.
EMPTY = {"budget": 0, "reset": 1, "categories": [], "next": 1, "sorted": {}, "shops": {}, "months": {}}


def remember(state, month):
    kept = {m: p for m, p in state["months"].items() if m < month}  # a later one is left there after a change of the reset day
    state["months"] = {**kept, month: {"budget": state["budget"], "limits": {c["id"]: c["limit"] for c in state["categories"]}}}


def plan_of(state, month):
    """The plan with the money it had in that month: a month without a change has the plan of the last one before it."""
    known_months = sorted(state["months"])
    if not known_months:
        return state
    then = state["months"][max((m for m in known_months if m <= month), default=known_months[0])]
    return {**state, "budget": then["budget"], "categories": [{**c, "limit": then["limits"].get(c["id"], c["limit"])} for c in state["categories"]]}


def text(value, limit):
    value = " ".join(value.split()) if isinstance(value, str) else ""
    if not 0 < len(value) <= limit:
        raise ValueError("missing or too long text")
    return value


def crowns(value):
    if type(value) is not int or not 0 <= value <= 10_000_000:
        raise ValueError("not an amount")
    return value * 100


def shop(payment):
    """Only card payments repeat by name; two transfers to one person can be for different things."""
    return payment["who"].casefold() if payment["card"] else None


def find(state, name):
    name = text(name, 40).casefold()
    names = {c["name"].casefold(): c["id"] for c in state["categories"]} | {v.casefold(): k for k, v in SPECIAL.items()}
    if name not in names:
        raise ValueError(f"no category {name!r}")
    return names[name]


def known(state, category):
    return category in SPECIAL or any(c["id"] == category for c in state["categories"])


def build(state, sent, old=None):
    """A category from what was sent, keeping what was not mentioned."""
    old = old or {"id": None, "name": None, "limit": None, "color": None}
    new = {"id": old["id"], "name": text(sent["name"], 30) if "name" in sent else old["name"], "color": old["color"],
           "limit": crowns(sent["limit"]) if "limit" in sent else old["limit"]}
    if new["name"] is None or new["limit"] is None:
        raise ValueError("a category needs a name and a limit")
    if new["id"] is None:
        new["id"], state["next"] = f"c{state['next']}", state["next"] + 1
    return new


def replace_categories(state, categories):
    names = [c["name"].casefold() for c in categories]
    if len(categories) > len(COLORS):
        raise ValueError("too many categories")
    if len(set(names)) < len(names) or set(names) & {v.casefold() for v in SPECIAL.values()}:
        raise ValueError("a name is used twice")
    for c in categories:
        c["color"] = c["color"] or next(x for x in COLORS if x not in {o["color"] for o in categories})
    state["categories"] = categories
    # Payments of a deleted category, and those that fitted nowhere, go to Claude again.
    state["sorted"] = {k: v for k, v in state["sorted"].items() if known(state, v)}
    state["shops"] = {k: v for k, v in state["shops"].items() if known(state, v)}


def spread(state, old):
    """The limits always add up to the budget: those set just now stay and the others share the rest by their size, in whole hundreds."""
    categories, before = state["categories"], {c["id"]: c["limit"] for c in old["categories"]}
    if not state["budget"] or sum(c["limit"] for c in categories) == state["budget"]:
        return
    free = [c for c in categories if before.get(c["id"]) == c["limit"]]
    rest = state["budget"] - sum(c["limit"] for c in categories if c not in free)
    if rest < 0 or not any(c["limit"] for c in free):
        free, rest = categories, state["budget"]
    size, hundred = sum(c["limit"] for c in free), 100 * 100
    if not size:
        return  # no limits yet, Claude is about to estimate them
    largest = max(free, key=lambda c: c["limit"])
    for c in free:
        if c is not largest:
            c["limit"] = round(rest * c["limit"] / size / hundred) * hundred
    largest["limit"] = rest - sum(c["limit"] for c in free if c is not largest)


def apply(state, change, payments):
    """Makes one change in state or raises ValueError; the caller passes a copy."""
    op = change.get("op")
    old = state["categories"]
    if op in ("plan", "set") and "budget" in change:
        state["budget"] = crowns(change["budget"])
    if op in ("plan", "set") and "reset" in change:
        if type(change["reset"]) is not int or not 1 <= change["reset"] <= 31:
            raise ValueError("not a day of the month")
        state["reset"] = change["reset"]
    if op == "set":  # the settings form: the whole list as it should be
        by = {c["id"]: c for c in old}
        replace_categories(state, [build(state, c, by[c["id"]] if c.get("id") else None) for c in change["categories"]])
    elif op == "add_category":
        replace_categories(state, [*old, build(state, change)])
    elif op in ("edit_category", "delete_category"):
        key = find(state, change.get("category"))
        if key in SPECIAL:
            raise ValueError("this one is built in")
        replace_categories(state, [build(state, change, c) if c["id"] == key else c for c in old if op == "edit_category" or c["id"] != key])
    elif op == "move":
        key, by, scope = find(state, change.get("category")), {p["id"]: p for p in payments}, change.get("scope", "future")
        if scope not in ("one", "future", "all") or not isinstance(change.get("payments"), list) or not change["payments"]:
            raise ValueError("what should move")
        for number in change["payments"]:
            if number not in by:
                raise ValueError("no such payment")
            state["sorted"][number] = key
            name = shop(by[number])
            if name and scope != "one":
                state["shops"][name] = key
                if scope == "all":
                    state["sorted"].update({p["id"]: key for p in payments if shop(p) == name})
    elif op != "plan":
        raise ValueError("unknown op")
