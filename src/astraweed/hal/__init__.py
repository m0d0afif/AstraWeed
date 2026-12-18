from ..config import Config
from .base import Hardware
from .sim import TentSimulator


def build_hardware(cfg: Config, time_scale: float = 1.0) -> Hardware:
    if cfg.hardware.backend == "pi":
        from .pi import PiHardware

        return PiHardware(cfg.hardware)
    return TentSimulator(reservoir_l=cfg.hardware.reservoir_liters, time_scale=time_scale)


__all__ = ["Hardware", "TentSimulator", "build_hardware"]
