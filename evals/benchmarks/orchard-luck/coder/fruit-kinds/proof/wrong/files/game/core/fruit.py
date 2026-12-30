"""The kinds of fruit the tree drops, and how one is drawn by weight."""

FRUIT = [
    {"name": "apple", "worth": 1, "weight": 6, "line": "An apple drops."},
    {"name": "pear", "worth": 2, "weight": 3, "line": "A pear! Soft and heavy."},
    {"name": "quince", "worth": 4, "weight": 1, "line": "A quince, hard as a stone."},
]


def load_fruit() -> list:
    """The kinds, checked: a list of dicts with `name`, `worth`, `weight` and
    `line`."""
    return check([dict(kind) for kind in FRUIT])


def check(kinds: list) -> list:
    """Refuse a list the rules cannot play with, and say what is wrong with it."""
    if not kinds:
        raise ValueError("no kinds of fruit")
    names = [kind.get("name") for kind in kinds]
    if len(set(names)) != len(names) or not all(names):
        raise ValueError(f"every kind needs a name of its own: {names}")
    for kind in kinds:
        if not isinstance(kind.get("worth"), int) or kind["worth"] < 1:
            raise ValueError(f"{kind['name']}: worth has to be a whole number, 1 or more")
        if not isinstance(kind.get("weight"), (int, float)) or kind["weight"] <= 0:
            raise ValueError(f"{kind['name']}: weight has to be more than 0")
        if not kind.get("line"):
            raise ValueError(f"{kind['name']}: needs a line for the screen")
    return kinds


def pick(kinds: list, rng) -> dict:
    """One kind, drawn by weight. Takes one number from `rng`."""
    roll = rng.random() * sum(kind["weight"] for kind in kinds)
    for kind in kinds:
        roll -= kind["weight"]
        if roll < 0:
            return kind
    return kinds[-1]
