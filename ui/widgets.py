from __future__ import annotations

import math
import sys
from dataclasses import dataclass

import pygame

from config.defaults import UI_DIR
from graphics.ui_renderer import UIRenderer
from ui import theme


class AnimatedValue:
    __slots__ = ("_epsilon", "speed", "target", "value")

    def __init__(self, value: float = 0.0, speed: float = 14.0) -> None:
        self.value = float(value)
        self.target = float(value)
        self.speed = max(0.01, float(speed))
        self._epsilon = 0.0005

    def set_target(self, target: float) -> None:
        self.target = float(target)

    def snap(self, value: float | None = None) -> None:
        if value is not None:
            self.target = float(value)
        self.value = self.target

    def update(self, dt: float) -> float:
        dt = max(0.0, float(dt))
        if dt <= 0.0:
            return self.value
        factor = 1.0 - math.exp(-self.speed * dt)
        self.value += (self.target - self.value) * factor
        if abs(self.target - self.value) <= self._epsilon:
            self.value = self.target
        return self.value

    def __float__(self) -> float:
        return self.value


class ScreenFade:
    __slots__ = ("alpha", "phase", "out_speed", "in_speed", "_pending")

    def __init__(self, out_speed: float = 6.0, in_speed: float = 4.2) -> None:
        self.alpha = 1.0
        self.phase = "in"
        self.out_speed = max(0.1, float(out_speed))
        self.in_speed = max(0.1, float(in_speed))
        self._pending = None

    @property
    def active(self) -> bool:
        return self._pending is not None

    def begin(self, callback) -> bool:
        if self._pending is not None:
            return False
        self._pending = callback
        self.phase = "out"
        return True

    def enter(self) -> None:
        self._pending = None
        self.alpha = 1.0
        self.phase = "in"

    def update(self, dt: float) -> None:
        dt = max(0.0, float(dt))
        if self.phase == "out":
            self.alpha = min(1.0, self.alpha + dt * self.out_speed)
            if self.alpha >= 1.0 and self._pending is not None:
                callback = self._pending
                self._pending = None
                self.phase = "in"
                callback()
        elif self.phase == "in":
            self.alpha = max(0.0, self.alpha - dt * self.in_speed)

    def overlay(self, ui, width: int, height: int) -> None:
        if self.alpha > 0.001:
            ui.draw_rect(0, 0, width, height, theme.BG, self.alpha)


sys.modules.setdefault("ui.animation", sys.modules[__name__])
NORMAL = "normal"
HOVER = "hover"
PRESSED = "pressed"
DISABLED = "disabled"
PRIMARY = "primary"
SECONDARY = "secondary"
GHOST = "ghost"
DANGER = "danger"


@dataclass
class Button:
    key: str
    label: str
    description: str = ""
    enabled: bool = True
    hovered: bool = False
    pressed: bool = False
    armed: bool = False

    def poll(self, inp, rect: pygame.Rect) -> None:
        if inp.mouse_clicked(1):
            pointer = getattr(inp, "mouse_press_position", inp.mouse_position)
        else:
            pointer = inp.mouse_position
        inside = bool(rect.collidepoint(pointer))
        self.hovered = bool(self.enabled and inside)
        if not self.enabled:
            self.armed = False
        elif inside and inp.mouse_clicked(1):
            self.armed = True
        if not inp.mouse_is_held(1) and (not inp.mouse_released(1)):
            self.armed = False
        self.pressed = bool(self.hovered and self.armed and inp.mouse_is_held(1))

    def activated(self, inp, rect: pygame.Rect) -> bool:
        if inp.mouse_released(1):
            pointer = getattr(inp, "mouse_release_position", inp.mouse_position)
        else:
            pointer = inp.mouse_position
        if (
            self.enabled
            and self.armed
            and inp.mouse_released(1)
            and rect.collidepoint(pointer)
        ):
            self.armed = False
            return True
        return False

    @property
    def state(self) -> str:
        if not self.enabled:
            return DISABLED
        if self.pressed:
            return PRESSED
        if self.hovered:
            return HOVER
        return NORMAL


def shadow_text(
    ui: UIRenderer,
    text: str,
    x: float,
    y: float,
    size: int,
    color,
    alpha: float = 1.0,
    bold: bool = False,
    align: str = "left",
    offset: float = 2.0,
) -> int:
    ui.draw_text(
        text, x + offset, y + offset, size, theme.BG, alpha * 0.62, bold, align
    )
    return ui.draw_text(text, x, y, size, color, alpha, bold, align)


def wrap_text(
    ui: UIRenderer,
    text: str,
    max_width: float,
    size: int,
    bold: bool = False,
    max_lines: int = 0,
) -> list[str]:
    words = str(text).split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if ui.measure_text(candidate, size, bold)[0] <= max_width:
            current = candidate
            continue
        lines.append(current)
        current = word
        if max_lines and len(lines) >= max_lines:
            return lines
    lines.append(current)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and ui.measure_text(last + "…", size, bold)[0] > max_width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…" if last else "…"
    return lines


def fit_text(
    ui: UIRenderer,
    text: str,
    size: int,
    max_width: float,
    bold: bool = False,
    minimum: int = 6,
) -> int:
    while size > minimum and ui.measure_text(text, size, bold)[0] > max_width:
        size -= 1
    return size


def pulse(
    seconds: float, speed: float = 1.8, low: float = 0.0, high: float = 1.0
) -> float:
    value = 0.5 + 0.5 * math.sin(float(seconds) * speed)
    return low + (high - low) * value


def draw_scanlines(
    ui: UIRenderer,
    width: int,
    height: int,
    seconds: float,
    color=theme.CYAN,
    alpha: float = 0.045,
    spacing: float = 46.0,
    speed: float = 22.0,
) -> None:
    if spacing <= 0:
        return
    offset = math.fmod(max(0.0, float(seconds)) * speed, spacing)
    y = -spacing + offset
    while y < height + spacing:
        ui.draw_rect(0, y, width, 1, color, alpha)
        y += spacing


def draw_corner_brackets(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    height: float,
    size: float,
    color,
    alpha: float = 0.9,
    thickness: float = 2.0,
) -> None:
    size = max(4.0, float(size))
    t = max(1.0, float(thickness))
    ui.draw_rect(x, y, size, t, color, alpha)
    ui.draw_rect(x, y, t, size, color, alpha)
    ui.draw_rect(x + width - size, y, size, t, color, alpha)
    ui.draw_rect(x + width - t, y, t, size, color, alpha)
    ui.draw_rect(x, y + height - t, size, t, color, alpha)
    ui.draw_rect(x, y + height - size, t, size, color, alpha)
    ui.draw_rect(x + width - size, y + height - t, size, t, color, alpha)
    ui.draw_rect(x + width - t, y + height - size, t, size, color, alpha)


def draw_vignette(
    ui: UIRenderer, width: int, height: int, strength: float = 0.2
) -> None:
    ui.draw_image(
        UI_DIR / "vignette.png", 0, 0, width, height, color=theme.BG, alpha=strength
    )


def draw_animated_backdrop(
    ui: UIRenderer,
    width: int,
    height: int,
    seconds: float,
    accent=theme.CYAN,
    density: float = 1.0,
) -> None:
    step = max(48.0, min(width, height) * 0.075)
    offset = math.fmod(seconds * 14.0, step)
    columns = int(width / step) + 2
    for index in range(columns):
        x = index * step - offset
        ui.draw_rect(x, 0, 1, height, accent, 0.02 * density)
    rows = int(height / step) + 2
    for index in range(rows):
        y = index * step + offset * 0.5
        ui.draw_rect(0, y, width, 1, accent, 0.016 * density)
    for index in range(3):
        shift = math.fmod(seconds * 9.0 + index * width / 3.0, width * 1.2)
        x = shift - width * 0.1
        ui.draw_line(x, height, x + height * 0.55, 0, accent, 1, 0.028 * density)
    for index in range(7):
        phase = seconds * (0.18 + index * 0.017) + index * 1.7
        px = (0.5 + 0.46 * math.sin(phase * 1.3 + index)) * width
        py = (0.5 + 0.42 * math.cos(phase + index * 0.9)) * height
        size = 2 + index % 2
        color = accent if index % 2 == 0 else theme.MAGENTA
        ui.draw_rect(px, py, size, size, color, 0.2 * density)


def draw_hero_reticle(
    ui: UIRenderer,
    cx: float,
    cy: float,
    radius: float,
    seconds: float,
    accent=theme.CYAN,
    alpha: float = 0.8,
) -> None:
    radius = max(12.0, float(radius))
    t = max(1.0, radius * 0.035)
    ui.draw_rect_outline(
        cx - radius, cy - radius, radius * 2, radius * 2, accent, t, alpha * 0.22
    )
    inner = radius * 0.62
    ui.draw_rect_outline(
        cx - inner, cy - inner, inner * 2, inner * 2, accent, t, alpha * 0.32
    )
    ui.draw_rect(cx - radius * 1.22, cy - t / 2, radius * 0.32, t, accent, alpha * 0.55)
    ui.draw_rect(cx + radius * 0.9, cy - t / 2, radius * 0.32, t, accent, alpha * 0.55)
    ui.draw_rect(cx - t / 2, cy - radius * 1.22, t, radius * 0.32, accent, alpha * 0.55)
    ui.draw_rect(cx - t / 2, cy + radius * 0.9, t, radius * 0.32, accent, alpha * 0.55)
    ui.draw_rect(cx - t, cy - t, t * 2, t * 2, accent, alpha * 0.9)
    for index in range(4):
        angle = seconds * 0.55 + index * math.pi / 2.0
        px = cx + math.cos(angle) * radius * 1.12
        py = cy + math.sin(angle) * radius * 1.12
        ui.draw_rect(px - t, py - t, t * 2, t * 2, theme.MAGENTA, alpha * 0.8)
    for index in range(12):
        angle = seconds * 0.16 + index * math.pi / 6.0
        px = cx + math.cos(angle) * radius * 0.84
        py = cy + math.sin(angle) * radius * 0.84
        ui.draw_rect(px - t * 0.6, py - t * 0.6, t * 1.2, t * 1.2, accent, alpha * 0.45)


def draw_mode_glyph(
    ui: UIRenderer,
    x: float,
    y: float,
    size: float,
    key: str,
    accent,
    alpha: float = 1.0,
    seconds: float = 0.0,
) -> None:
    icon_path = UI_DIR / "icons" / f"{key}.png"
    ui.draw_image(icon_path, x, y, size, size, color=accent, alpha=alpha)


def draw_panel(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    height: float,
    scale: float,
    accent=theme.CYAN,
    fill_alpha: float = 0.92,
    border_alpha: float = 0.32,
    top_bar: bool = True,
    brackets: bool = True,
    bracket_alpha: float = 0.55,
) -> None:
    if width <= 0 or height <= 0:
        return
    ui.draw_rect(x, y, width, height, theme.PANEL, fill_alpha)
    ui.draw_rect_outline(x, y, width, height, accent, 1, border_alpha)
    if top_bar:
        ui.draw_rect(x, y, width, max(2.0, theme.scaled(3, scale)), accent, 0.92)
    if brackets:
        draw_corner_brackets(
            ui,
            x,
            y,
            width,
            height,
            theme.scaled(16, scale),
            accent,
            bracket_alpha,
            max(1.0, theme.scaled(2, scale)),
        )


def draw_focus_glow(
    ui: UIRenderer, rect: pygame.Rect, accent, amount: float, scale: float
) -> None:
    amount = theme.clamp01(amount)
    if amount <= 0.01:
        return
    pad = theme.scaled(3, scale)
    ui.draw_rect_outline(
        rect.x - pad,
        rect.y - pad,
        rect.width + pad * 2,
        rect.height + pad * 2,
        accent,
        max(1.0, theme.scaled(2, scale)),
        0.1 + 0.32 * amount,
    )


def draw_divider(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    scale: float,
    color=theme.PANEL_LIGHT,
    alpha: float = 0.8,
) -> None:
    ui.draw_rect(x, y, width, max(1.0, theme.scaled(1, scale)), color, alpha)


def draw_badge(
    ui: UIRenderer,
    x: float,
    y: float,
    text: str,
    scale: float,
    accent=theme.CYAN,
    filled: bool = False,
    alpha: float = 1.0,
) -> int:
    size = theme.font("micro", scale)
    text_w, text_h = ui.measure_text(text, size, True)
    pad_x = theme.scaled(9, scale)
    pad_y = theme.scaled(4, scale)
    width = text_w + pad_x * 2
    height = text_h + pad_y * 2
    if filled:
        ui.draw_rect(x, y, width, height, accent, 0.2 * alpha)
    ui.draw_rect_outline(x, y, width, height, accent, 1, 0.55 * alpha)
    ui.draw_rect(x, y, max(1.0, theme.scaled(2, scale)), height, accent, 0.9 * alpha)
    ui.draw_text(
        text,
        x + pad_x,
        y + pad_y,
        size,
        accent if not filled else theme.TEXT,
        alpha,
        True,
    )
    return int(width)


def draw_section_header(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    title: str,
    scale: float,
    accent=theme.CYAN,
    subtitle: str = "",
    right_text: str = "",
) -> int:
    size = theme.font("label", scale)
    ui.draw_text(title, x, y, size, accent, 0.98, True)
    line_y = y + theme.scaled(20, scale)
    draw_divider(ui, x, line_y, width, scale, accent, 0.28)
    if right_text:
        ui.draw_text(right_text, x + width, y, size, theme.MUTED, 0.9, True, "right")
    if subtitle:
        ui.draw_text(
            subtitle,
            x,
            line_y + theme.scaled(6, scale),
            theme.font("micro", scale),
            theme.MUTED,
            0.9,
        )
        return int(line_y - y + theme.scaled(24, scale))
    return int(line_y - y + theme.scaled(8, scale))


def draw_stat_box(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    height: float,
    scale: float,
    label: str,
    value: str,
    accent=theme.CYAN,
    value_size: int | None = None,
    alpha: float = 1.0,
    align: str = "left",
) -> None:
    ui.draw_rect(x, y, width, height, theme.PANEL_LIGHT, 0.34 * alpha)
    ui.draw_rect(x, y, max(1.0, theme.scaled(2, scale)), height, accent, 0.72 * alpha)
    pad = theme.scaled(10, scale)
    ui.draw_text(
        label,
        x + pad,
        y + theme.scaled(7, scale),
        theme.font("micro", scale),
        theme.DIM,
        alpha,
    )
    size = value_size or theme.font("subtitle", scale)
    text_x = x + width - pad if align == "right" else x + pad
    ui.draw_text(
        value,
        text_x,
        y + height - theme.scaled(8, scale) - size,
        size,
        accent,
        alpha,
        True,
        align,
    )


def draw_metric_row(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    scale: float,
    label: str,
    value: str,
    accent=theme.TEXT,
    alpha: float = 1.0,
    label_size: int | None = None,
    value_size: int | None = None,
) -> float:
    label_size = label_size or theme.font("caption", scale)
    value_size = value_size or theme.font("body", scale)
    ui.draw_text(label, x, y, label_size, theme.MUTED, 0.92 * alpha)
    ui.draw_text(value, x + width, y, value_size, accent, alpha, True, "right")
    height = max(label_size, value_size) + theme.scaled(8, scale)
    draw_divider(
        ui,
        x,
        y + height - theme.scaled(4, scale),
        width,
        scale,
        theme.PANEL_LIGHT,
        0.55 * alpha,
    )
    return height


def draw_progress_bar(
    ui: UIRenderer,
    x: float,
    y: float,
    width: float,
    height: float,
    ratio: float,
    scale: float,
    accent=theme.CYAN,
    alpha: float = 1.0,
    track_alpha: float = 0.26,
) -> None:
    ratio = theme.clamp01(ratio)
    height = max(2.0, float(height))
    ui.draw_rect(x, y, width, height, theme.PANEL_LIGHT, track_alpha * alpha)
    fill = max(0.0, width * ratio)
    if fill > 0.0:
        ui.draw_rect(x, y, fill, height, accent, 0.9 * alpha)
        ui.draw_rect(
            x,
            y,
            min(width, fill + max(1.0, theme.scaled(2, scale))),
            height,
            theme.TEXT,
            0.18 * alpha,
        )


def draw_button(
    ui: UIRenderer,
    rect: pygame.Rect,
    label: str,
    state: str,
    scale: float,
    accent=theme.CYAN,
    variant: str = GHOST,
    hover: float = 0.0,
    align: str = "left",
    trailing: bool = True,
    subtitle: str = "",
    label_size: int | None = None,
) -> None:
    hover = theme.clamp01(hover)
    if state == DISABLED:
        hover = 0.0
    active = state in (HOVER, PRESSED)
    hover = max(hover, 1.0 if active else 0.0)
    pressed = state == PRESSED
    if variant == PRIMARY:
        base_fill, border, bar = (0.22, 0.9, 0.95)
        text_color = theme.TEXT
    elif variant == DANGER:
        accent = theme.MAGENTA
        base_fill, border, bar = (0.1, 0.58, 0.8)
        text_color = theme.MAGENTA
    elif variant == SECONDARY:
        base_fill, border, bar = (0.11, 0.6, 0.85)
        text_color = theme.TEXT
    else:
        base_fill, border, bar = (0.0, 0.24, 0.36)
        text_color = theme.MUTED
    fill_alpha = base_fill + hover * (0.1 if variant != PRIMARY else 0.08)
    if pressed:
        fill_alpha += 0.08
    border_alpha = border + hover * (0.06 if variant == PRIMARY else 0.34)
    bar_alpha = bar + hover * 0.05
    if fill_alpha > 0.0:
        ui.draw_rect(rect.x, rect.y, rect.width, rect.height, accent, fill_alpha)
    if hover > 0.02:
        ui.draw_rect(rect.x, rect.y, rect.width, rect.height, accent, 0.05 * hover)
    ui.draw_rect(
        rect.x, rect.y, max(1.0, theme.scaled(3, scale)), rect.height, accent, bar_alpha
    )
    ui.draw_rect_outline(
        rect.x, rect.y, rect.width, rect.height, accent, 1, border_alpha
    )
    if variant == PRIMARY:
        ui.draw_rect(
            rect.x + theme.scaled(3, scale),
            rect.y,
            rect.width - theme.scaled(3, scale),
            max(1.0, theme.scaled(2, scale)),
            accent,
            0.85,
        )
    pad = theme.scaled(18, scale)
    text_x = rect.centerx if align == "center" else rect.x + pad
    if subtitle:
        title_size = theme.font("body", scale)
        sub_size = theme.font("micro", scale)
        title_y = rect.y + theme.scaled(7, scale)
        sub_y = title_y + title_size + theme.scaled(1, scale)
        shadow_text(
            ui, label, text_x, title_y, title_size, text_color, 1.0, True, align
        )
        ui.draw_text(subtitle, text_x, sub_y, sub_size, theme.MUTED, 0.9, False, align)
    else:
        size = label_size or theme.font(
            "subtitle" if variant == PRIMARY else "body", scale
        )
        text_y = rect.centery - size * 0.62
        shadow_text(ui, label, text_x, text_y, size, text_color, 1.0, True, align)
    if trailing and active:
        ui.draw_text(
            "›",
            rect.x + rect.width - theme.scaled(18, scale),
            rect.centery - theme.font("subtitle", scale) * 0.62,
            theme.font("subtitle", scale),
            accent,
            0.95,
            True,
            "right",
        )


def draw_icon_button(
    ui: UIRenderer,
    rect: pygame.Rect,
    glyph: str,
    state: str,
    scale: float,
    accent=theme.CYAN,
) -> None:
    active = state in (HOVER, PRESSED)
    ui.draw_rect(
        rect.x, rect.y, rect.width, rect.height, accent, 0.14 if active else 0.05
    )
    ui.draw_rect_outline(
        rect.x, rect.y, rect.width, rect.height, accent, 1, 0.65 if active else 0.25
    )
    ui.draw_text(
        glyph,
        rect.centerx,
        rect.centery - theme.font("subtitle", scale) * 0.62,
        theme.font("subtitle", scale),
        accent if active else theme.MUTED,
        0.95,
        True,
        "center",
    )


def state_colors(
    state: str, accent=theme.CYAN
) -> tuple[tuple[int, int, int], float, float]:
    if state == DISABLED:
        return (theme.DIM, 0.035, 0.18)
    if state == PRESSED:
        return (accent, 0.24, 0.95)
    if state == HOVER:
        return (accent, 0.13, 0.7)
    return (theme.MUTED, 0.0, 0.22)


def progress_ratio(value: float, maximum: float) -> float:
    if maximum <= 0.0:
        return 0.0
    return theme.clamp01(float(value) / float(maximum))
