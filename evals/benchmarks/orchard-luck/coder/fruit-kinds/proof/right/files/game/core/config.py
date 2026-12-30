"""Every number the designer may want to change (AGENTS.md rule 6).

`OrchardConfig` holds the values a match is played with. `TUNABLES` describes
each one for the designer: a label, a range, the default and a line of help.
The two have to agree, and tests/test_orchard.py checks that they do.
"""
from dataclasses import dataclass


@dataclass
class OrchardConfig:
    target: int = 30
    wasp_chance: float = 0.2
    rival_bank_at: int = 8


TUNABLES = [
    {"name": "target", "label": "Apples to win", "min": 10, "max": 100, "default": 30,
     "help": "The first player to bank this many apples wins the match."},
    {"name": "wasp_chance", "label": "Chance of a wasp", "min": 0.0, "max": 1.0, "default": 0.2,
     "help": "How often a shake brings down a wasp, which empties the basket and ends the turn."},
    {"name": "rival_bank_at", "label": "Rival banks at", "min": 1, "max": 30, "default": 8,
     "help": "The rival banks as soon as its basket holds this many apples."},
]
