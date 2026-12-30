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
        if view["basket"] >= self._config.rival_bank_at:
            return "bank"
        # Enough to win the match: take it.
        if view["stores"][view["seat"]] + view["basket"] >= view["target"]:
            return "bank"
        return "shake"

    def choose_gamble(self, view: dict, options: list) -> str:
        """The designer's rule: the rival never takes double or nothing."""
        return "keep"
