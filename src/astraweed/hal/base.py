"""Hardware abstraction layer: everything ASTRA touches goes through this interface."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Telemetry


class Hardware(ABC):
    """Implement this once per physical setup. The simulator implements it too."""

    @abstractmethod
    def read(self) -> Telemetry: ...

    # --- climate ---------------------------------------------------------
    @abstractmethod
    def set_light(self, on: bool, pct: int) -> None: ...

    @abstractmethod
    def set_fan(self, pct: int) -> None: ...

    @abstractmethod
    def set_exhaust(self, pct: int) -> None: ...

    @abstractmethod
    def set_humidifier(self, on: bool) -> None: ...

    @abstractmethod
    def set_dehumidifier(self, on: bool) -> None: ...

    # --- water -----------------------------------------------------------
    @abstractmethod
    def set_air_pump(self, on: bool) -> None: ...

    @abstractmethod
    def set_circulation_pump(self, on: bool) -> None: ...

    @abstractmethod
    def dose(self, channel: str, ml: float) -> None:
        """channel: dose_a | dose_b | ph_down | ph_up"""

    @abstractmethod
    def top_off(self, liters: float) -> None: ...

    # --- vision ----------------------------------------------------------
    def snapshot(self) -> bytes | None:
        """JPEG bytes of the canopy, or None when no camera is present."""
        return None

    def record_audio(self, seconds: float = 5) -> bytes | None:
        """WAV bytes from a microphone in the tent, or None when there is no microphone."""
        return None

    def close(self) -> None:  # noqa: B027  # pragma: no cover - optional
        pass
