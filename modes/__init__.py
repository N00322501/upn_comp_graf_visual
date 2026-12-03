from __future__ import annotations

import sys

from modes.base import ModeContext, ModeFrame, ModeRules, TrainingMode
from modes.registry import (
    ModeInfo,
    PrecisionMode,
    ReflexMode,
    SpeedMode,
    TrackingMode,
    create_mode,
    mode_entries,
    mode_label,
)

sys.modules.setdefault("modes.precision", sys.modules[__name__])
sys.modules.setdefault("modes.reflex", sys.modules[__name__])
sys.modules.setdefault("modes.speed", sys.modules[__name__])
sys.modules.setdefault("modes.tracking", sys.modules[__name__])
__all__ = [
    "ModeContext",
    "ModeFrame",
    "ModeInfo",
    "ModeRules",
    "PrecisionMode",
    "ReflexMode",
    "SpeedMode",
    "TrackingMode",
    "TrainingMode",
    "create_mode",
    "mode_entries",
    "mode_label",
]
