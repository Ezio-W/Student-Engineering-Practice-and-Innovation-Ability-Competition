from __future__ import annotations

from abc import ABC, abstractmethod
from models import CommandRequest, SystemSnapshot


class NetworkEngine(ABC):
    """Abstract interface shared by the Python simulator and live Mininet/SDN engine."""

    @abstractmethod
    async def tick(self) -> None:
        """Advance simulation state or pull fresh telemetry from the controller."""

    @abstractmethod
    async def apply_command(self, cmd: CommandRequest) -> SystemSnapshot:
        """Apply a user or judge control command and return updated state."""

    @abstractmethod
    def get_snapshot(self) -> SystemSnapshot:
        """Return the latest SystemSnapshot."""

    @abstractmethod
    async def reset(self) -> SystemSnapshot:
        """Reset scenario and policies back to healthy baseline."""
