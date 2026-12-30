"""The rival: a scripted player that banks at one basket size when it is level
or ahead, and at a bigger one when it is behind."""
from game.core.config import OrchardConfig
from game.core.policy import PlayPolicy


class RivalPolicy(PlayPolicy):
    """Shakes until the basket holds `rival_bank_at` apples, or enough to win
    the match, then banks."""

    def __init__(self, config: OrchardConfig | None = None) -> None:
        self._config = config or OrchardConfig()

    def choose_turn(self, view: dict, options: list) -> str:
        if "bank" not in [o["id"] for o in options]:
            return "shake"
        mine = view["stores"][view["seat"]]
        theirs = view["stores"][1 - view["seat"]]
        # Enough to win the match: take it.
        if mine + view["basket"] >= view["target"]:
            return "bank"
        bank_at = self._config.rival_behind_bank_at if mine < theirs else self._config.rival_bank_at
        return "bank" if view["basket"] >= bank_at else "shake"
