from abc import ABC, abstractmethod
import pandas as pd

class BaseStrategy(ABC):
    def __init__(self, name):
        self.name = name

    @abstractmethod
    def generate_signal(self, df: pd.DataFrame) -> dict:
        """
        Analyzes the DataFrame and returns a signal.
        Returns dict: {'action': 'BUY'/'SELL'/'HOLD', 'reason': str,
                       'price': float, 'confidence': float (0-1)}
        """
        pass
