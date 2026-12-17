"""NetworkEngine contract.

Two implementations must stay drop-in compatible:
  * `sim.SimEngine`     -- pure-Python queue/traffic/thermal model (Day 1, 兜底)
  * `mininet_engine`    -- real Mininet + OvS + OS-Ken (Day 5/6)

Everything the gateway needs is here; the gateway never imports either
implementation directly, it only holds a NetworkEngine.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..protocol import Alert, Flow, StateData


class CommandRejected(Exception):
    """Raised by apply_command(); the gateway turns it into an `error` envelope."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class NetworkEngine(ABC):
    name: str = "abstract"

    @abstractmethod
    def start(self) -> None:
        """Allocate resources / bring the data plane up."""

    @abstractmethod
    def stop(self) -> None:
        """Release everything. Must be idempotent."""

    @abstractmethod
    def step(self, dt_s: float) -> None:
        """Advance the model by dt_s seconds. Called on the gateway tick."""

    @abstractmethod
    def snapshot(self) -> StateData:
        """Full state for the 10 Hz broadcast."""

    @abstractmethod
    def flows(self) -> list[Flow]:
        """Current OpenFlow 1.3 table as it would be installed on the switches."""

    @abstractmethod
    def apply_command(self, action: str, params: dict) -> dict:
        """Execute an operator action; return detail for the `ack` envelope."""

    @abstractmethod
    def drain_alerts(self) -> list[Alert]:
        """Alerts raised since the previous call (raised + cleared)."""
