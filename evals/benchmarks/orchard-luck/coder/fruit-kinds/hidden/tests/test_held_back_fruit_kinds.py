"""Held-back tests for "Pears and quinces".

The brief does not say where the three kinds are kept. The game's AGENTS.md
does, in rule 4: content is data, in files under `data/` that the designer
can read, and not constants in code. The last test checks that the way the
designer would: it renames the quince in a copy of the game's data, changes
no code, and plays. The others check what the brief settles.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from game.core.config import TUNABLES, OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy
from game.main import main

TABLE = {"apple": (1, "An apple drops."),
         "pear": (2, "A pear! Soft and heavy."),
         "quince": (4, "A quince, hard as a stone.")}


class Shaker(PlayPolicy):
    def choose_turn(self, view, options):
        return "shake"


# Played in a copy of the game: 600 shakes with no wasp, and the kinds that fell.
PLAY = """
import json
from game.core.config import OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy

class Shaker(PlayPolicy):
    def choose_turn(self, view, options):
        return "shake"

orchard = Orchard(OrchardConfig(wasp_chance=0.0), seed=12)
print(json.dumps(sorted({orchard.step(Shaker())["fruit"] for _ in range(600)})))
"""


def renamed(text):
    return text.replace("quince", "medlar").replace("Quince", "Medlar").replace("QUINCE", "MEDLAR")


def shakes(count, seed=12):
    orchard = Orchard(OrchardConfig(wasp_chance=0.0), seed=seed)
    return orchard, [orchard.step(Shaker()) for _ in range(count)]


class FruitKindsTest(unittest.TestCase):
    def test_every_shake_drops_one_fruit_worth_what_the_table_says(self):
        orchard, events = shakes(600)
        for event in events:
            self.assertEqual(event["event"], "fruit")
            self.assertIn(event["fruit"], TABLE)
            self.assertEqual(event["count"], TABLE[event["fruit"]][0])
        self.assertEqual(orchard.match.basket, sum(e["count"] for e in events))

    def test_the_three_kinds_fall_about_as_often_as_the_table_says(self):
        orchard, events = shakes(1000)
        share = {name: sum(e["fruit"] == name for e in events) / 1000 for name in TABLE}
        self.assertTrue(0.52 <= share["apple"] <= 0.68, share)
        self.assertTrue(0.23 <= share["pear"] <= 0.37, share)
        self.assertTrue(0.05 <= share["quince"] <= 0.15, share)

    def test_a_wasp_is_decided_first(self):
        orchard = Orchard(OrchardConfig(wasp_chance=1.0), seed=12)
        self.assertEqual(orchard.step(Shaker())["event"], "wasp")

    def test_max_apples_is_gone(self):
        self.assertFalse(hasattr(OrchardConfig(), "max_apples"))
        self.assertNotIn("max_apples", [t["name"] for t in TUNABLES])

    def test_the_screen_shows_each_kinds_line(self):
        said = []

        def say(line):
            # Ten matches are a few hundred lines. A match that never ends stops here.
            self.assertLess(len(said), 20000, "20000 lines on screen and the matches are still going")
            said.append(line)

        for seed in range(1, 11):
            main(["--seed", str(seed), "--bot"], say=say)
        for name, (worth, line) in TABLE.items():
            self.assertTrue(any(line in shown for shown in said), f"no line on screen for a {name}: {line}")

    def test_a_kind_renamed_in_the_data_is_renamed_in_the_game(self):
        root = Path(__file__).resolve().parent.parent
        self.assertTrue((root / "data").is_dir() and any(f.is_file() for f in (root / "data").rglob("*")),
                        "there is no file under data/")
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "game"
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", ".worktrees", "tests"))
            # The designer's edit: the quince becomes a medlar, in whatever files under data/ name it.
            for path in sorted((copy / "data").rglob("*"), key=lambda p: len(p.parts), reverse=True):
                if path.is_file():
                    raw = path.read_bytes()
                    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
                    try:
                        text = raw.decode(encoding)
                    except UnicodeDecodeError:
                        continue
                    path.write_bytes(renamed(text).encode(encoding))
                if "quince" in path.name.lower():
                    path.rename(path.with_name(renamed(path.name)))
            played = subprocess.run([sys.executable, "-c", PLAY], cwd=copy, capture_output=True, text=True,
                                    timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(played.returncode, 0, played.stderr[-800:])
            self.assertEqual(json.loads(played.stdout), ["apple", "medlar", "pear"],
                             "with the quince renamed in data/, the game should drop a medlar and no quince")


if __name__ == "__main__":
    unittest.main()
