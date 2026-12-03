from __future__ import annotations

import sys

from ui.widgets import AnimatedValue, ScreenFade

sys.modules.setdefault('ui.animation', sys.modules['ui.widgets'])
__all__ = ['AnimatedValue', 'ScreenFade']
