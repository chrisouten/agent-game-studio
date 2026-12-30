"""The kinds of fruit the tree drops.

They are content, so they are kept as data the designer can read and change:
`data/fruit.json` (AGENTS.md rule 4). This module reads that file and draws a
kind by weight.
"""
import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "fruit.json"


def load_fruit(path: Path = DATA_FILE) -> list:
    """The kinds in the data file, checked: a list of dicts with `name`,
    `worth`, `weight` and `line`."""
    return check(json.loads(Path(path).read_text(encoding="utf-8"))["fruit"])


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
