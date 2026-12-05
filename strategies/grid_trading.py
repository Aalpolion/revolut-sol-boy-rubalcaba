import logging
from typing import Dict, List

from .base import BaseStrategy
from config import GRID_CONFIG


class GridTradingStrategy(BaseStrategy):
    """
    Grid Trading strategy (logic is mainly executed inside OrderManager).

    This class currently acts as a marker so that the engine can run in
    grid mode. All price-based grid decisions are handled in
    OrderManager.process_grid_tick().
    """

    def __init__(self) -> None:
        super().__init__("GRID_Trading")
        self.logger = logging.getLogger("GridStrategy")
        # Expose the configured grid for other components if needed
        self.grid_config: Dict[str, Dict] = GRID_CONFIG

    def generate_signal(self, df) -> dict:
        """
        Not used for grid trading. Kept only to satisfy BaseStrategy interface.
        """
        return {
            "action": "HOLD",
            "reason": "Grid strategy uses real-time ticks instead of SMA signals.",
        }

