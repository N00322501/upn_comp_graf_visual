from __future__ import annotations

import math

BASE_WIDTH = 1920
BASE_HEIGHT = 1080


def _hex(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


BG = _hex("#080D18")
BG_SOFT = _hex("#111B2B")
SURFACE = BG_SOFT
PANEL = (13, 22, 37)
PANEL_LIGHT = (26, 40, 62)
CYAN = _hex("#00E5FF")
BLUE = _hex("#168BFF")
MAGENTA = _hex("#D946EF")
VIOLET = (139, 92, 255)
TEXT = _hex("#EAF4FF")
MUTED = _hex("#8FA4BD")
DIM = (90, 110, 135)
DANGER = (255, 86, 110)
SUCCESS = (46, 230, 180)
GOLD = (255, 208, 56)
WHITE = (255, 255, 255)
MODE_ACCENTS: dict[str, tuple[int, int, int]] = {
    "precision": CYAN,
    "reflex": MAGENTA,
    "speed": BLUE,
    "tracking": VIOLET,
}
FONT_SIZES: dict[str, int] = {
    "display": 104,
    "hero": 76,
    "title": 46,
    "heading": 32,
    "subtitle": 22,
    "body": 16,
    "label": 13,
    "caption": 11,
    "micro": 10,
}
SPACES: dict[str, int] = {
    "xs": 4,
    "sm": 6,
    "md": 10,
    "lg": 14,
    "xl": 20,
    "2xl": 28,
    "3xl": 40,
    "4xl": 56,
    "5xl": 80,
}
BUTTON_HEIGHT = 58
BUTTON_HEIGHT_PRIMARY = 66
CARD_MIN_WIDTH = 220
PANEL_PADDING = 24
TOUCH_TARGET = 44
LINE_HEIGHT = 1.45


def ui_scale(width: int, height: int) -> float:
    return max(0.55, min(width / BASE_WIDTH, height / BASE_HEIGHT))


def scaled(value: float, scale: float) -> int:
    return max(1, int(round(value * scale)))


def font(token: str, scale: float) -> int:
    return scaled(FONT_SIZES.get(token, FONT_SIZES["body"]), scale)


def space(token: str, scale: float) -> int:
    return scaled(SPACES.get(token, SPACES["md"]), scale)


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    if len(value) != 6:
        return CYAN
    try:
        return _hex(value)
    except ValueError:
        return CYAN


def with_alpha(
    color: tuple[int, int, int], alpha: float
) -> tuple[tuple[int, int, int], float]:
    return (color, alpha)


def resolution_label(width: int, height: int) -> str:
    return f"{width}×{height}"


def format_seconds(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def mix(first, second, amount: float):
    amount = clamp01(amount)
    return tuple((round(a + (b - a) * amount) for a, b in zip(first, second)))


def lighten(color, amount: float = 0.16):
    return mix(color, WHITE, amount)


def darken(color, amount: float = 0.16):
    return mix(color, BG, amount)


def alpha(color, value: float):
    return with_alpha(color, clamp01(value))


def ease_out_cubic(value: float) -> float:
    value = clamp01(value)
    return 1.0 - (1.0 - value) ** 3


def ease_in_out_cubic(value: float) -> float:
    value = clamp01(value)
    return 4.0 * value**3 if value < 0.5 else 1.0 - (-2.0 * value + 2.0) ** 3 / 2.0


def smoothstep(value: float) -> float:
    value = clamp01(value)
    return value * value * (3.0 - 2.0 * value)


def lerp(first: float, second: float, amount: float) -> float:
    return first + (second - first) * clamp01(amount)


def pulse(
    seconds: float, speed: float = 1.8, low: float = 0.0, high: float = 1.0
) -> float:
    value = 0.5 + 0.5 * math.sin(float(seconds) * speed)
    return low + (high - low) * value


def fit_size(
    ui, text: str, token: str, scale: float, max_width: float, bold: bool = False
) -> int:
    size = font(token, scale)
    while size > 6 and ui.measure_text(text, size, bold)[0] > max_width:
        size -= 1
    return size


def rect_inside(rect, x: float, y: float, width: float, height: float) -> bool:
    return (
        rect.x >= x
        and rect.y >= y
        and (rect.right <= x + width)
        and (rect.bottom <= y + height)
    )


def format_clock(seconds: float) -> str:
    total = max(0, int(math.ceil(float(seconds))))
    return f"{total // 60:02d}:{total % 60:02d}"


def format_points(points: int) -> str:
    return f"{max(0, int(points)):06d}"
