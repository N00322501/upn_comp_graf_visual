from __future__ import annotations

import sys

from config.defaults import (
    CUSTOM,
    DIFFICULTY_PRESETS,
    EASY,
    HARD,
    NORMAL,
    PROFILES,
    DifficultyProfile,
    difficulty_label,
    profile_for,
    resolve_target_settings,
)

sys.modules.setdefault("gameplay.difficulty", sys.modules[__name__])
__all__ = [
    "CUSTOM",
    "DIFFICULTY_PRESETS",
    "EASY",
    "HARD",
    "NORMAL",
    "PROFILES",
    "DifficultyProfile",
    "difficulty_label",
    "profile_for",
    "resolve_target_settings",
]
