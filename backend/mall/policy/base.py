"""R1: the decision policy sits behind this interface; HTTP and the simulation never depend on a concrete policy."""
from abc import ABC, abstractmethod

from mall.sim.model import Event, ItemParams


class Policy(ABC):
    name = "abstract"

    def plan(self, items: dict[str, ItemParams], events: list[Event]) -> None:
        """Called once at /day/load with the whole day. Baselines need no planning."""

    @abstractmethod
    def decide(self, seq: int, item_id: str, qty: int, shelf_qty: int) -> int:
        """Units of this online line to take from the shelf."""
