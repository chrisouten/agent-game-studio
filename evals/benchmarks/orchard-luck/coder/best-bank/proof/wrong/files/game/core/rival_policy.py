"""The rival: a scripted player that banks at a fixed basket size."""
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
        # Ten or more ahead: protect the lead and bank at half the usual number.
        bank_at = self._config.rival_bank_at // 2 if mine - theirs >= 10 else self._config.rival_bank_at
        if view["basket"] >= bank_at:
            return "bank"
        # Enough to win the match: take it.
        if view["stores"][view["seat"]] + view["basket"] >= view["target"]:
            return "bank"
        return "shake"
