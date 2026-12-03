from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

import pygame
from gameplay.difficulty import difficulty_label, profile_for

from config.defaults import (
    DIFFICULTY_LABELS,
    DIFFICULTY_PRESETS,
    DURATION_MODES,
    OPTIONAL_OBJECTIVES,
    TRAINING_MODE_LABELS,
    TRAINING_MODE_TAGLINES,
    TRAINING_MODES,
    Settings,
)
from gameplay.objectives import objective_spec
from gameplay.ranks import RankEvaluation, evaluate_rank
from graphics.ui_renderer import UIRenderer
from ui import theme, widgets
from ui.animation import AnimatedValue
from ui.theme import format_clock, format_points
from ui.widgets import Button

if TYPE_CHECKING:
    from gameplay.session import MatchSummary
log = logging.getLogger(__name__)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _clamp_int(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


class MatchSetupMenu:
    LEFT_ROWS = (
        "mode",
        "mode_param",
        "duration",
        "custom_duration",
        "max_errors",
        "difficulty",
        "radius_scale",
        "move_speed",
        "spawn_interval_scale",
        "max_active_delta",
        "distance_scale",
    )
    RIGHT_ROWS = (
        "optional_objective",
        "base_points",
        "small_bonus",
        "far_bonus",
        "small_radius",
        "far_distance",
        "combo_step",
        "combo_max",
        "combo_reset",
    )
    ACTIONS = ("start", "settings", "back")
    ALL_ROWS = (*LEFT_ROWS, *RIGHT_ROWS, *ACTIONS)
    LABELS = {
        "mode": "MODO",
        "mode_param": "PARÁMETRO DEL MODO",
        "duration": "DURACIÓN",
        "custom_duration": "DURACIÓN PERSONALIZADA",
        "max_errors": "MÁXIMO DE ERRORES",
        "difficulty": "DIFICULTAD",
        "radius_scale": "TAMAÑO DE OBJETIVO",
        "move_speed": "VELOCIDAD DE OBJETIVO",
        "spawn_interval_scale": "FRECUENCIA DE APARICIÓN",
        "max_active_delta": "CANTIDAD SIMULTÁNEA",
        "distance_scale": "DISTANCIA",
        "optional_objective": "OBJETIVO OPCIONAL",
        "base_points": "ACIERTO NORMAL",
        "small_bonus": "BONUS OBJETIVO PEQUEÑO",
        "far_bonus": "BONUS OBJETIVO LEJANO",
        "small_radius": "RADIO PARA BONUS PEQUEÑO",
        "far_distance": "DISTANCIA PARA BONUS LEJANO",
        "combo_step": "INCREMENTO DE COMBO",
        "combo_max": "MULTIPLICADOR MÁXIMO",
        "combo_reset": "REINICIAR COMBO AL FALLAR",
    }
    HINTS = {
        "mode": "Precisión, Reflejos, Velocidad o Seguimiento.",
        "mode_param": "Ajusta el parámetro principal del modo seleccionado.",
        "duration": "30, 60, 90 segundos o una duración personalizada.",
        "custom_duration": "Se usa cuando la duración es PERSONALIZADA.",
        "max_errors": "En Entrenamiento, si superas esta cantidad de errores pierdes (← hasta SIN LÍMITE).",
        "difficulty": "Fácil, Normal, Difícil o Personalizada.",
        "radius_scale": "Escala el radio de todos los objetivos.",
        "move_speed": "Deriva de los objetivos; 0 los deja fijos.",
        "spawn_interval_scale": "Menor valor = aparición más frecuente.",
        "max_active_delta": "Suma o resta objetivos simultáneos.",
        "distance_scale": "Escala las distancias mínima y máxima.",
        "optional_objective": "Elige un objetivo opcional y su recompensa durante la partida.",
        "base_points": "Puntos por acierto antes de bonus y combo.",
        "small_bonus": "Puntos extra si el objetivo es pequeño.",
        "far_bonus": "Puntos extra si el objetivo está lejos.",
        "small_radius": "Radio máximo considerado objetivo pequeño.",
        "far_distance": "Distancia mínima considerada objetivo lejano.",
        "combo_step": "Multiplicador añadido por cada acierto consecutivo.",
        "combo_max": "Tope del multiplicador de combo.",
        "combo_reset": "Un fallo devuelve el combo a cero si está activo.",
        "start": "Inicia la cuenta atrás y la partida.",
        "settings": "Ajustes de cámara, ventana, audio y retícula.",
        "back": "Vuelve a la selección de modos sin iniciar partida.",
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.selected = "duration"
        self.buttons = {
            "start": Button("start", "INICIAR PARTIDA"),
            "settings": Button("settings", "AJUSTES"),
            "back": Button("back", "VOLVER A MODOS"),
        }
        self._pressed_row: str | None = None
        self._hover = {key: AnimatedValue(0.0, 20.0) for key in self.ALL_ROWS}

    def update(self, inp, width: int, height: int) -> str | None:
        rows = self.ALL_ROWS
        idx = rows.index(self.selected) if self.selected in rows else 0
        if inp.was_pressed(pygame.K_UP) or inp.was_pressed(pygame.K_w):
            self.selected = rows[(idx - 1) % len(rows)]
        elif inp.was_pressed(pygame.K_DOWN) or inp.was_pressed(pygame.K_s):
            self.selected = rows[(idx + 1) % len(rows)]
        rects = self._row_rects(width, height)
        for key in self.ACTIONS:
            btn = self.buttons[key]
            rect = rects[key]
            btn.poll(inp, rect)
            if btn.hovered:
                self.selected = key
            if btn.activated(inp, rect):
                return key
        for key, rect in rects.items():
            if key in self.ACTIONS:
                continue
            if rect.collidepoint(inp.mouse_position):
                self.selected = key
                if inp.mouse_clicked(1):
                    self._pressed_row = key
                if inp.mouse_released(1):
                    if self._pressed_row == key:
                        scale = theme.ui_scale(width, height)
                        mx = inp.mouse_position[0]
                        step_dir = (
                            -1
                            if rect.right - theme.scaled(226, scale)
                            <= mx
                            <= rect.right - theme.scaled(112, scale)
                            else 1
                        )
                        self._adjust(key, step_dir)
                    self._pressed_row = None
                break
        if not inp.mouse_is_held(1):
            self._pressed_row = None
        left = inp.was_pressed(pygame.K_LEFT) or inp.was_pressed(pygame.K_a)
        right = inp.was_pressed(pygame.K_RIGHT) or inp.was_pressed(pygame.K_d)
        enter = inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER)
        if left or right:
            self._adjust(self.selected, 1 if right else -1)
        elif enter:
            if self.selected in self.ACTIONS:
                return self.selected
            self._adjust(self.selected, 1)
        if inp.was_pressed(pygame.K_ESCAPE):
            return "back"
        return None

    def _adjust(self, key: str, direction: int) -> None:
        m, d, s, modes = (
            self.settings.match,
            self.settings.difficulty,
            self.settings.scoring,
            self.settings.modes,
        )
        if key == "mode":
            idx = (
                TRAINING_MODES.index(modes.selected)
                if modes.selected in TRAINING_MODES
                else 0
            )
            modes.selected = TRAINING_MODES[(idx + direction) % len(TRAINING_MODES)]
        elif key == "mode_param":
            sel = modes.selected
            if sel == "precision":
                modes.precision.group_size = _clamp_int(
                    modes.precision.group_size + direction, 1, 6
                )
            elif sel == "reflex":
                modes.reflex.penalty = _clamp_int(
                    modes.reflex.penalty + direction * 25, 0, 1000
                )
            elif sel == "speed":
                modes.speed.duration = _clamp_int(
                    modes.speed.duration + direction * 5, 15, 600
                )
            else:
                modes.tracking.points_per_second = _clamp_int(
                    modes.tracking.points_per_second + direction * 5, 0, 500
                )
        elif key == "duration":
            idx = DURATION_MODES.index(m.duration_mode)
            m.duration_mode = DURATION_MODES[(idx + direction) % len(DURATION_MODES)]
        elif key == "custom_duration":
            m.custom_duration = _clamp_int(m.custom_duration + direction * 5, 15, 600)
            m.duration_mode = "custom"
        elif key == "max_errors":
            m.max_errors = _clamp_int(m.max_errors + direction, -1, 50)
        elif key == "optional_objective":
            idx = (
                OPTIONAL_OBJECTIVES.index(m.optional_objective)
                if m.optional_objective in OPTIONAL_OBJECTIVES
                else 0
            )
            m.optional_objective = OPTIONAL_OBJECTIVES[
                (idx + direction) % len(OPTIONAL_OBJECTIVES)
            ]
        elif key == "difficulty":
            idx = DIFFICULTY_PRESETS.index(d.preset)
            d.preset = DIFFICULTY_PRESETS[(idx + direction) % len(DIFFICULTY_PRESETS)]
            if d.preset != "custom":
                p = profile_for(d)
                d.radius_scale, d.move_speed, d.spawn_interval_scale = (
                    p.radius_scale,
                    p.move_speed,
                    p.spawn_interval_scale,
                )
                d.max_active_delta, d.distance_scale = (
                    p.max_active_delta,
                    p.distance_scale,
                )
        elif key in (
            "radius_scale",
            "move_speed",
            "spawn_interval_scale",
            "max_active_delta",
            "distance_scale",
        ):
            d.preset = "custom"
            if key == "radius_scale":
                d.radius_scale = round(
                    _clamp(d.radius_scale + direction * 0.05, 0.4, 2.0), 2
                )
            elif key == "move_speed":
                d.move_speed = round(
                    _clamp(d.move_speed + direction * 0.05, 0.0, 3.0), 2
                )
            elif key == "spawn_interval_scale":
                d.spawn_interval_scale = round(
                    _clamp(d.spawn_interval_scale + direction * 0.05, 0.3, 2.5), 2
                )
            elif key == "max_active_delta":
                d.max_active_delta = _clamp_int(d.max_active_delta + direction, -6, 6)
            elif key == "distance_scale":
                d.distance_scale = round(
                    _clamp(d.distance_scale + direction * 0.05, 0.5, 1.6), 2
                )
        elif key == "base_points":
            s.base_points = _clamp_int(s.base_points + direction * 25, 10, 2000)
        elif key == "small_bonus":
            s.small_bonus = _clamp_int(s.small_bonus + direction * 10, 0, 1000)
        elif key == "far_bonus":
            s.far_bonus = _clamp_int(s.far_bonus + direction * 10, 0, 1000)
        elif key == "small_radius":
            s.small_radius = round(
                _clamp(s.small_radius + direction * 0.05, 0.2, 2.0), 2
            )
        elif key == "far_distance":
            s.far_distance = round(_clamp(s.far_distance + direction, 2.0, 60.0), 1)
        elif key == "combo_step":
            s.combo_step = round(_clamp(s.combo_step + direction * 0.05, 0.0, 1.0), 2)
        elif key == "combo_max":
            s.combo_max = round(_clamp(s.combo_max + direction * 0.25, 1.0, 10.0), 2)
        elif key == "combo_reset":
            s.combo_reset_on_miss = not s.combo_reset_on_miss

    def value_for(self, key: str) -> str:
        m, d, s, modes = (
            self.settings.match,
            self.settings.difficulty,
            self.settings.scoring,
            self.settings.modes,
        )
        dispatch = {
            "mode": lambda: TRAINING_MODE_LABELS.get(
                modes.selected, modes.selected.upper()
            ),
            "mode_param": lambda: (
                f"{modes.precision.group_size} POR GRUPO"
                if modes.selected == "precision"
                else f"-{modes.reflex.penalty} PTS"
                if modes.selected == "reflex"
                else f"{modes.speed.duration} s"
                if modes.selected == "speed"
                else f"{modes.tracking.points_per_second} PTS/S"
            ),
            "duration": lambda: (
                f"{m.duration_mode} s"
                if m.duration_mode != "custom"
                else "PERSONALIZADA"
            ),
            "custom_duration": lambda: f"{m.custom_duration} s",
            "max_errors": lambda: (
                "SIN LÍMITE"
                if m.max_errors < 0
                else "0 (SIN MARGEN)"
                if m.max_errors == 0
                else f"MÁX. {m.max_errors}"
            ),
            "difficulty": lambda: DIFFICULTY_LABELS.get(d.preset, d.preset.upper()),
            "radius_scale": lambda: f"×{d.radius_scale:.2f}",
            "move_speed": lambda: f"{d.move_speed:.2f}",
            "spawn_interval_scale": lambda: f"×{d.spawn_interval_scale:.2f}",
            "max_active_delta": lambda: f"{d.max_active_delta:+d}",
            "distance_scale": lambda: f"×{d.distance_scale:.2f}",
            "optional_objective": lambda: objective_spec(m.optional_objective).label,
            "base_points": lambda: f"{s.base_points} PTS",
            "small_bonus": lambda: f"+{s.small_bonus} PTS",
            "far_bonus": lambda: f"+{s.far_bonus} PTS",
            "small_radius": lambda: f"≤ {s.small_radius:.2f} m",
            "far_distance": lambda: f"≥ {s.far_distance:.1f} m",
            "combo_step": lambda: f"+{s.combo_step:.2f}×",
            "combo_max": lambda: f"×{s.combo_max:.2f}",
            "combo_reset": lambda: "SÍ" if s.combo_reset_on_miss else "NO",
        }
        getter = dispatch.get(key)
        return getter() if getter else ""

    def _label_for(self, key: str) -> str:
        if key != "mode_param":
            return self.LABELS[key]
        return {
            "precision": "OBJETIVOS POR GRUPO",
            "reflex": "PENALIZACIÓN POR ESCAPE",
            "speed": "DURACIÓN DEL MODO",
            "tracking": "PUNTOS POR SEGUNDO",
        }.get(self.settings.modes.selected, "PARÁMETRO DEL MODO")

    def _effective_duration(self) -> int:
        if self.settings.modes.selected == "speed":
            return int(self.settings.modes.speed.duration)
        return int(self.settings.match.duration_seconds)

    def _hint_for(self, key: str) -> str:
        selected = self.settings.modes.selected
        if key == "mode":
            return TRAINING_MODE_TAGLINES.get(selected, self.HINTS["mode"])
        if key == "mode_param":
            return {
                "precision": "Objetivos que aparecen juntos en cada ráfaga.",
                "reflex": "Puntos restados cuando un objetivo expira.",
                "speed": "Duración propia del modo, independiente de la global.",
                "tracking": "Puntos acreditados por cada segundo sobre el objetivo.",
            }.get(selected, self.HINTS["mode_param"])
        if key == "duration" and selected == "speed":
            return "En Velocidad manda la duración propia del modo."
        if key == "optional_objective":
            spec = objective_spec(self.settings.match.optional_objective)
            if spec.key == "none":
                return spec.reward_desc
            return f"{spec.goal_desc} → {spec.reward_desc}"
        return self.HINTS.get(key, "")

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        seconds: float = 0.0,
        dt: float = 0.0,
    ) -> None:
        scale = theme.ui_scale(width, height)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.9)
        widgets.draw_animated_backdrop(ui, width, height, seconds, theme.CYAN, 0.35)
        widgets.draw_vignette(ui, width, height, 0.18)
        panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
        panel_h = min(height - theme.scaled(30, scale), theme.scaled(870, scale))
        x, y = ((width - panel_w) / 2, (height - panel_h) / 2)
        widgets.draw_panel(
            ui,
            x,
            y,
            panel_w,
            panel_h,
            scale,
            accent=theme.CYAN,
            fill_alpha=0.96,
            border_alpha=0.34,
        )
        widgets.draw_badge(
            ui,
            x + theme.scaled(44, scale),
            y + theme.scaled(22, scale),
            "PARTIDA // CONFIGURACIÓN",
            scale,
            theme.CYAN,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "CONFIGURAR PARTIDA",
            x + theme.scaled(44, scale),
            y + theme.scaled(48, scale),
            theme.font("title", scale),
            theme.TEXT,
            1.0,
            True,
        )
        ui.draw_text(
            "MODO, DURACIÓN, DIFICULTAD Y PUNTUACIÓN",
            x + theme.scaled(46, scale),
            y + theme.scaled(100, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
        )
        ui.draw_text(
            f"{TRAINING_MODE_LABELS.get(self.settings.modes.selected, '—')}  ·  PERFIL {difficulty_label(self.settings.difficulty)}  ·  {self._effective_duration()} s  ·  {self.value_for('max_errors')}",
            x + panel_w - theme.scaled(46, scale),
            y + theme.scaled(56, scale),
            theme.font("body", scale),
            theme.CYAN,
            0.95,
            True,
            "right",
        )
        widgets.draw_divider(
            ui,
            x + theme.scaled(44, scale),
            y + theme.scaled(124, scale),
            panel_w - theme.scaled(88, scale),
            scale,
            theme.PANEL_LIGHT,
            0.9,
        )
        self._render_group(
            ui,
            "PARTIDA",
            self.LEFT_ROWS,
            x + theme.scaled(48, scale),
            y + theme.scaled(138, scale),
            theme.scaled(530, scale),
            scale,
            dt,
            theme.CYAN,
        )
        self._render_group(
            ui,
            "PUNTUACIÓN",
            self.RIGHT_ROWS,
            x + theme.scaled(650, scale),
            y + theme.scaled(138, scale),
            theme.scaled(540, scale),
            scale,
            dt,
            theme.MAGENTA,
        )
        rects = self._row_rects(width, height)
        for key in self.ACTIONS:
            btn, rect = (self.buttons[key], rects[key])
            selected = key == self.selected
            state = (
                widgets.HOVER if btn.state == widgets.NORMAL and selected else btn.state
            )
            active = state in (widgets.HOVER, widgets.PRESSED)
            self._hover[key].set_target(1.0 if active else 0.0)
            hover = self._hover[key].update(dt)
            accent = (
                theme.CYAN
                if key == "start"
                else theme.MAGENTA
                if key == "back"
                else theme.BLUE
            )
            variant = widgets.PRIMARY if key == "start" else widgets.SECONDARY
            if active:
                widgets.draw_focus_glow(ui, rect, accent, hover, scale)
            widgets.draw_button(
                ui,
                rect,
                btn.label,
                state,
                scale,
                accent=accent,
                variant=variant,
                hover=hover,
                align="center",
                trailing=False,
                label_size=theme.font("body", scale),
            )
        hint = self._hint_for(self.selected)
        widgets.shadow_text(
            ui,
            hint,
            x + panel_w / 2,
            y + panel_h - theme.scaled(148, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
            align="center",
        )
        ui.draw_text(
            "↑ ↓ ELEGIR   ·   ← → AJUSTAR   ·   ENTER CONFIRMAR   ·   ESC VOLVER",
            x + panel_w / 2,
            y + panel_h - theme.scaled(38, scale),
            theme.font("caption", scale),
            theme.DIM,
            0.95,
            align="center",
        )

    def _render_group(
        self,
        ui: UIRenderer,
        title: str,
        keys: tuple[str, ...],
        x: float,
        y: float,
        width: float,
        scale: float,
        dt: float,
        accent,
    ) -> None:
        widgets.draw_section_header(ui, x, y, width, title, scale, accent)
        row_h = theme.scaled(44, scale)
        row_y = y + theme.scaled(36, scale)
        for key in keys:
            selected = key == self.selected
            self._hover[key].set_target(1.0 if selected else 0.0)
            hover = self._hover[key].update(dt)
            if selected:
                ui.draw_rect(
                    x - theme.scaled(8, scale),
                    row_y,
                    width + theme.scaled(16, scale),
                    row_h - theme.scaled(4, scale),
                    accent,
                    0.08 + 0.04 * hover,
                )
                ui.draw_rect(
                    x - theme.scaled(8, scale),
                    row_y,
                    max(1.0, theme.scaled(3, scale)),
                    row_h - theme.scaled(4, scale),
                    accent,
                    0.95,
                )
            widgets.shadow_text(
                ui,
                self._label_for(key),
                x + theme.scaled(8, scale),
                row_y + theme.scaled(7, scale),
                theme.font("body", scale),
                theme.TEXT if selected else theme.MUTED,
                1.0 if selected else 0.84,
            )
            ui.draw_text(
                self.value_for(key),
                x + width - theme.scaled(18, scale),
                row_y + theme.scaled(7, scale),
                theme.font("body", scale),
                accent if selected else theme.TEXT,
                1.0,
                True,
                "right",
            )
            if selected:
                ui.draw_text(
                    "‹",
                    x + width - theme.scaled(210, scale),
                    row_y + theme.scaled(4, scale),
                    theme.font("subtitle", scale),
                    accent,
                    0.9,
                )
                ui.draw_text(
                    "›",
                    x + width - theme.scaled(8, scale),
                    row_y + theme.scaled(4, scale),
                    theme.font("subtitle", scale),
                    accent,
                    0.9,
                )
            widgets.draw_divider(
                ui,
                x,
                row_y + row_h - theme.scaled(4, scale),
                width,
                scale,
                theme.PANEL_LIGHT,
                0.55,
            )
            row_y += row_h

    def _row_rects(self, width: int, height: int) -> dict[str, pygame.Rect]:
        scale = theme.ui_scale(width, height)
        panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
        panel_h = min(height - theme.scaled(30, scale), theme.scaled(870, scale))
        x, y = ((width - panel_w) / 2, (height - panel_h) / 2)
        row_h = theme.scaled(44, scale)
        left_x, right_x = (
            int(x + theme.scaled(40, scale)),
            int(x + theme.scaled(642, scale)),
        )
        top = int(y + theme.scaled(170, scale))
        left_w, right_w = (int(theme.scaled(530, scale)), int(theme.scaled(540, scale)))
        rects: dict[str, pygame.Rect] = {}
        for idx, key in enumerate(self.LEFT_ROWS):
            rects[key] = pygame.Rect(left_x, top + idx * row_h, left_w, row_h)
        for idx, key in enumerate(self.RIGHT_ROWS):
            rects[key] = pygame.Rect(right_x, top + idx * row_h, right_w, row_h)
        gap = theme.scaled(12, scale)
        btn_w = int((panel_w - theme.scaled(80, scale) - 2 * gap) / 3)
        btn_h = theme.scaled(54, scale)
        btn_y = int(y + panel_h - theme.scaled(112, scale))
        for idx, key in enumerate(self.ACTIONS):
            rects[key] = pygame.Rect(
                int(x + theme.scaled(40, scale) + idx * (btn_w + gap)),
                btn_y,
                btn_w,
                btn_h,
            )
        return rects


class CountdownOverlay:
    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        remaining: float,
        duration: int,
        difficulty: str,
        mode_label: str = "",
        max_errors: int | None = None,
    ) -> None:
        scale = theme.ui_scale(width, height)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.58)
        widgets.draw_vignette(ui, width, height, 0.26)
        pw, ph = (theme.scaled(560, scale), theme.scaled(330, scale))
        x, y = ((width - pw) / 2, (height - ph) / 2)
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=theme.CYAN,
            fill_alpha=0.9,
            border_alpha=0.38,
        )
        widgets.draw_badge(
            ui,
            x + theme.scaled(30, scale),
            y + theme.scaled(22, scale),
            "PREPARACIÓN // CUENTA ATRÁS",
            scale,
            theme.CYAN,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "PREPARADO",
            width / 2,
            y + theme.scaled(54, scale),
            theme.font("subtitle", scale),
            theme.CYAN,
            1.0,
            True,
            "center",
        )
        number = max(1, int(math.ceil(remaining)))
        fraction = max(0.0, min(1.0, remaining - math.floor(remaining)))
        pulse = 1.0 - 0.08 * math.sin((1.0 - fraction) * math.pi)
        widgets.shadow_text(
            ui,
            str(number),
            width / 2,
            y + theme.scaled(74, scale),
            int(theme.scaled(120, scale) * pulse),
            theme.TEXT,
            1.0,
            True,
            "center",
        )
        lbl = f"{mode_label}  ·  " if mode_label else ""
        err_part = (
            f"  ·  MÁX. {max_errors} ERRORES" if max_errors is not None else ""
        )
        info_line = (
            f"{lbl}{difficulty}  ·  {int(duration)} S{err_part}"
            if max_errors is not None
            else f"{lbl}{difficulty}  ·  {int(duration)} SEGUNDOS"
        )
        widgets.shadow_text(
            ui,
            info_line,
            width / 2,
            y + ph - theme.scaled(92, scale),
            theme.fit_size(ui, info_line, "body", scale, pw - theme.scaled(48, scale), True),
            theme.MUTED,
            0.95,
            True,
            "center",
        )
        seg_w = (pw - theme.scaled(60, scale) - 2 * theme.scaled(8, scale)) / 3
        for idx in range(3):
            ui.draw_rect(
                x + theme.scaled(30, scale) + idx * (seg_w + theme.scaled(8, scale)),
                y + ph - theme.scaled(52, scale),
                seg_w,
                theme.scaled(4, scale),
                theme.CYAN if idx < number else theme.PANEL_LIGHT,
                0.9 if idx < number else 0.55,
            )
        ui.draw_text(
            "ESC CANCELA LA PARTIDA",
            width / 2,
            y + ph + theme.scaled(26, scale),
            theme.font("caption", scale),
            theme.DIM,
            0.95,
            align="center",
        )


class ResultsMenu:
    OPTIONS = (
        ("repeat", "VOLVER A JUGAR", "Misma configuración, nueva cuenta atrás."),
        (
            "setup",
            "CAMBIAR CONFIGURACIÓN",
            "Ajusta duración, dificultad, puntuación y modo.",
        ),
        ("menu", "MENÚ PRINCIPAL", "Cierra el resumen y vuelve al inicio."),
        ("exit", "SALIR", "Cierra la aplicación."),
    )

    def __init__(self) -> None:
        self.selected = 0
        self.buttons = [Button(act, lbl, desc) for act, lbl, desc in self.OPTIONS]
        self._hover = [AnimatedValue(0.0, 18.0) for _ in self.OPTIONS]
        self._reveal = AnimatedValue(0.0, 7.0)
        self._score = AnimatedValue(0.0, 9.0)
        self._accuracy = AnimatedValue(0.0, 10.0)
        self._summary_ref = None

    def update(self, inp, width: int, height: int) -> str | None:
        count = len(self.OPTIONS)
        if inp.was_pressed(pygame.K_LEFT) or inp.was_pressed(pygame.K_a):
            self.selected = (self.selected - 1) % count
        elif inp.was_pressed(pygame.K_RIGHT) or inp.was_pressed(pygame.K_d):
            self.selected = (self.selected + 1) % count
        elif inp.was_pressed(pygame.K_UP) or inp.was_pressed(pygame.K_w):
            self.selected = (self.selected - 2) % count
        elif inp.was_pressed(pygame.K_DOWN) or inp.was_pressed(pygame.K_s):
            self.selected = (self.selected + 2) % count
        rects = self._option_rects(width, height)
        for idx, (btn, rect) in enumerate(zip(self.buttons, rects)):
            btn.poll(inp, rect)
            if btn.hovered:
                self.selected = idx
            if btn.activated(inp, rect):
                return btn.key
        if inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER):
            return self.OPTIONS[self.selected][0]
        if inp.was_pressed(pygame.K_ESCAPE):
            return "menu"
        return None

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        summary: MatchSummary,
        record=None,
        seconds: float = 0.0,
        dt: float = 0.0,
        history=None,
    ) -> None:
        scale = theme.ui_scale(width, height)
        option_rects = self._option_rects(width, height)
        stats = summary.stats
        mode = summary.mode
        rank = evaluate_rank(summary)
        accent = theme.MODE_ACCENTS.get(mode.key, theme.CYAN) if mode else theme.CYAN
        if summary is not self._summary_ref:
            self._summary_ref = summary
            self._reveal.snap(0.0)
            self._score.snap(0.0)
            self._accuracy.snap(0.0)
        self._reveal.update(dt)
        reveal = theme.ease_out_cubic(self._reveal.value)
        self._score.set_target(float(stats.points))
        self._accuracy.set_target(float(rank.effective_accuracy))
        score_val = self._score.update(dt)
        acc_val = self._accuracy.update(dt)
        for idx in range(len(self.OPTIONS)):
            active = idx == self.selected or self.buttons[idx].hovered
            self._hover[idx].set_target(1.0 if active else 0.0)
            self._hover[idx].update(dt)
        failed = bool(getattr(summary, "failed", False))
        max_errors = getattr(summary, "max_errors", None)
        elapsed_time = float(getattr(summary, "elapsed", summary.duration) or 0.0)
        panel_accent = theme.DANGER if failed else theme.MAGENTA
        ui.draw_rect(0, 0, width, height, theme.BG, 0.9)
        widgets.draw_animated_backdrop(
            ui, width, height, seconds, theme.DANGER if failed else accent, 0.75
        )
        widgets.draw_vignette(ui, width, height, 0.24)
        panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
        panel_h = min(height - theme.scaled(30, scale), theme.scaled(900, scale))
        x, y = ((width - panel_w) / 2, (height - panel_h) / 2)
        widgets.draw_panel(
            ui,
            x,
            y,
            panel_w,
            panel_h,
            scale,
            panel_accent,
            0.97,
            0.45,
            True,
            True,
            0.65,
        )
        widgets.draw_badge(
            ui,
            x + theme.scaled(44, scale),
            y + theme.scaled(20, scale),
            "ENTRENAMIENTO // DERROTA" if failed else "INFORME // RESULTADOS",
            scale,
            panel_accent,
            True,
        )
        widgets.shadow_text(
            ui,
            "PARTIDA PERDIDA" if failed else "INFORME DE RENDIMIENTO",
            x + theme.scaled(44, scale),
            y + theme.scaled(50, scale),
            theme.font("title", scale),
            theme.DANGER if failed else theme.TEXT,
            1.0,
            True,
        )
        widgets.shadow_text(
            ui,
            mode.label if mode else "PARTIDA RÁPIDA",
            x + panel_w - theme.scaled(44, scale),
            y + theme.scaled(56, scale),
            theme.font("subtitle", scale),
            accent,
            0.96,
            True,
            "right",
        )
        if failed and max_errors is not None:
            sub = (
                f"SUPERASTE EL MÁXIMO DE {max_errors} ERRORES ({stats.errors} COMETIDOS)"
                f"  ·  SOBREVIVISTE {format_clock(elapsed_time)} DE {format_clock(summary.duration)}"
                f"  ·  {summary.difficulty.upper()}"
            )
        else:
            sub = f"{summary.difficulty.upper()}  ·  {format_clock(summary.duration)}  ·  {stats.shots} DISPAROS"
            if max_errors is not None:
                sub += f"  ·  ERRORES {stats.errors}/{max_errors}"
            elif mode and mode.objective:
                sub += f"  ·  {mode.objective}"
            obj_lbl = getattr(summary, "objective_label", "")
            obj_cmp = int(getattr(summary, "objective_completions", 0))
            if obj_lbl:
                sub += f"  ·  RECOMPENSA {obj_lbl} ×{obj_cmp}"
        sub_sz = theme.fit_size(
            ui, sub, "caption", scale, panel_w - theme.scaled(88, scale)
        )
        ui.draw_text(
            sub,
            x + theme.scaled(46, scale),
            y + theme.scaled(108, scale),
            sub_sz,
            theme.DANGER if failed else theme.MUTED,
            0.95,
        )
        hero_y = y + theme.scaled(132, scale)
        hero_h = theme.scaled(176, scale)
        gap = theme.scaled(12, scale)
        left_x = x + theme.scaled(44, scale)
        hero_inner_w = panel_w - theme.scaled(88, scale)
        left_w = int(hero_inner_w * 0.34)
        mid_w = int(hero_inner_w * 0.31)
        mid_x = left_x + left_w + gap
        widgets.draw_panel(
            ui, left_x, hero_y, left_w, hero_h, scale, accent, 0.58, 0.35, True, False
        )
        ui.draw_text(
            "PUNTUACIÓN TOTAL",
            left_x + theme.scaled(18, scale),
            hero_y + theme.scaled(12, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.95,
        )
        score_txt = format_points(int(round(score_val)))
        score_sz = theme.fit_size(
            ui, score_txt, "hero", scale, left_w - theme.scaled(68, scale), True
        )
        widgets.shadow_text(
            ui,
            score_txt,
            left_x + theme.scaled(16, scale),
            hero_y + theme.scaled(30, scale),
            score_sz,
            accent,
            1.0,
            True,
        )
        ui.draw_text(
            "PTS",
            left_x + left_w - theme.scaled(18, scale),
            hero_y + theme.scaled(44, scale),
            theme.font("caption", scale),
            theme.DIM,
            0.9,
            True,
            "right",
        )
        if failed:
            r_line = "DERROTA  ·  LÍMITE DE ERRORES SUPERADO"
            r_col, r_alp = (theme.DANGER, theme.pulse(seconds, 2.2, 0.75, 1.0))
        elif record is None:
            r_line, r_col, r_alp = ("SIN RÉCORD REGISTRADO", theme.MUTED, 0.92)
        elif record.duplicate:
            r_line, r_col, r_alp = (
                f"PARTIDA YA REGISTRADA  ·  MEJOR {record.best_points} PTS",
                theme.MUTED,
                0.92,
            )
        elif record.is_new_record:
            gain = (
                max(0, int(record.best_points) - int(record.previous_best))
                if record.previous_best > 0
                else 0
            )
            r_line = (
                f"NUEVO RÉCORD  ·  +{gain} PTS SOBRE {record.previous_best}"
                if record.previous_best > 0
                else f"PRIMER RÉCORD  ·  {record.best_points} PTS"
            )
            r_col, r_alp = (theme.MAGENTA, theme.pulse(seconds, 2.0, 0.72, 1.0))
        else:
            r_line = f"RÉCORD PERSONAL {record.best_points} PTS  ·  FALTAN {max(0, int(record.best_points) - int(stats.points))}"
            r_col, r_alp = (theme.CYAN, 0.95)
        r_sz = theme.fit_size(
            ui, r_line, "caption", scale, left_w - theme.scaled(36, scale), True
        )
        widgets.shadow_text(
            ui,
            r_line,
            left_x + theme.scaled(18, scale),
            hero_y + hero_h - theme.scaled(28, scale),
            r_sz,
            r_col,
            r_alp,
            True,
        )
        self._draw_rank_card(
            ui, mid_x, hero_y, mid_w, hero_h, scale, rank, reveal, seconds
        )
        right_x = mid_x + mid_w + gap
        right_w = x + panel_w - theme.scaled(44, scale) - right_x
        widgets.draw_panel(
            ui,
            right_x,
            hero_y,
            right_w,
            hero_h,
            scale,
            theme.MAGENTA,
            0.58,
            0.35,
            True,
            False,
        )
        ui.draw_text(
            "PRECISIÓN",
            right_x + theme.scaled(18, scale),
            hero_y + theme.scaled(12, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.95,
        )
        widgets.shadow_text(
            ui,
            f"{acc_val:.1f}%",
            right_x + right_w - theme.scaled(18, scale),
            hero_y + theme.scaled(10, scale),
            theme.font("hero", scale),
            theme.MAGENTA,
            1.0,
            True,
            "right",
        )
        bar_x = right_x + theme.scaled(18, scale)
        bar_w = right_w - theme.scaled(36, scale)
        bar_y = hero_y + theme.scaled(104, scale)
        widgets.draw_progress_bar(
            ui,
            bar_x,
            bar_y,
            bar_w,
            theme.scaled(6, scale),
            acc_val / 100.0,
            scale,
            theme.MAGENTA,
            1.0,
        )
        ui.draw_rect(
            bar_x + bar_w * 0.7,
            bar_y - theme.scaled(2, scale),
            max(1.0, theme.scaled(1, scale)),
            theme.scaled(10, scale),
            theme.TEXT,
            0.42,
        )
        ui.draw_text(
            f"ACIERTOS {stats.hits}  ·  FALLOS {stats.misses}  ·  DESTRUIDOS {stats.destroyed}",
            bar_x,
            hero_y + theme.scaled(124, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.92,
        )
        detail = (
            f"MEJOR PRECISIÓN {record.best_accuracy:.1f}%  ·  MEJOR COMBO ×{record.best_combo}"
            if record
            else "SIN DATOS DE RÉCORD"
        )
        if record and record.best_reaction > 0.0:
            detail += f"  ·  REACCIÓN {record.best_reaction * 1000.0:.0f} MS"
        ui.draw_text(
            detail,
            bar_x,
            hero_y + theme.scaled(146, scale),
            theme.fit_size(ui, detail, "micro", scale, bar_w),
            theme.DIM,
            0.92,
        )
        grid_y = y + theme.scaled(328, scale)
        box_gap = theme.scaled(12, scale)
        box_w = (panel_w - theme.scaled(88, scale) - box_gap * 3) / 4
        box_h = theme.scaled(74, scale)
        rxn_ready = stats.reaction_samples > 0
        err_box_lbl = "ERRORES" if max_errors is not None else "FALLOS"
        err_box_val = (
            f"{stats.errors}/{max_errors}"
            if max_errors is not None
            else f"{stats.misses}"
        )
        time_box_val = (
            format_clock(elapsed_time) if failed else format_clock(summary.duration)
        )
        boxes = (
            ("DISPAROS", f"{stats.shots}", theme.CYAN),
            ("ACIERTOS", f"{stats.hits}", theme.SUCCESS),
            (err_box_lbl, err_box_val, theme.DANGER),
            ("DESTRUIDOS", f"{stats.destroyed}", accent),
            ("COMBO MÁXIMO", f"×{stats.max_combo}", theme.MAGENTA),
            ("TIEMPO", time_box_val, theme.DANGER if failed else theme.BLUE),
            (
                "REACCIÓN MEDIA",
                f"{stats.average_reaction * 1000.0:.0f} MS" if rxn_ready else "—",
                theme.BLUE,
            ),
            (
                "MEJOR REACCIÓN",
                f"{stats.best_reaction * 1000.0:.0f} MS" if rxn_ready else "—",
                theme.BLUE,
            ),
        )
        for idx, (lbl, val, col) in enumerate(boxes):
            bx = left_x + idx % 4 * (box_w + box_gap)
            by = grid_y + idx // 4 * (box_h + box_gap)
            widgets.draw_stat_box(
                ui,
                bx,
                by,
                box_w,
                box_h,
                scale,
                lbl,
                val,
                col,
                theme.font("subtitle", scale),
                reveal,
            )
        hist_y = y + theme.scaled(510, scale)
        hist_h = theme.scaled(220, scale)
        inner_w = panel_w - theme.scaled(88, scale)
        left_w = int(inner_w * 0.56)
        right_x = left_x + left_w + gap
        right_w = inner_w - left_w - gap
        widgets.draw_panel(
            ui, left_x, hist_y, left_w, hist_h, scale, accent, 0.5, 0.3, True, False
        )
        widgets.draw_panel(
            ui,
            right_x,
            hist_y,
            right_w,
            hist_h,
            scale,
            theme.MAGENTA,
            0.5,
            0.3,
            True,
            False,
        )
        runs = [r for r in history or [] if r]
        chronological = list(reversed(runs))
        prev_pts = [int(r.points) for r in chronological]
        avg = sum(prev_pts) / len(prev_pts) if prev_pts else 0.0
        best_prev = max(prev_pts) if prev_pts else 0
        header_sub = (
            f"MEDIA {avg:.0f} PTS  ·  MEJOR {best_prev} PTS  ·  {len(prev_pts)} PARTIDAS"
            if prev_pts
            else ""
        )
        widgets.draw_section_header(
            ui,
            left_x + theme.scaled(18, scale),
            hist_y + theme.scaled(14, scale),
            left_w - theme.scaled(36, scale),
            "EVOLUCIÓN // PARTIDAS ANTERIORES",
            scale,
            accent,
            header_sub,
        )
        chart_x = left_x + theme.scaled(18, scale)
        chart_top = hist_y + theme.scaled(54, scale)
        chart_bottom = hist_y + hist_h - theme.scaled(32, scale)
        chart_h = chart_bottom - chart_top
        chart_w = left_w - theme.scaled(36, scale)
        lbl_sz = theme.font("micro", scale)
        if prev_pts:
            vals = prev_pts + [int(stats.points)]
            m_val = max(1, max(vals))
            b_gap = max(1, int(theme.scaled(4, scale)))
            bw = max(2.0, (chart_w - b_gap * (len(vals) - 1)) / len(vals))
            for idx, v in enumerate(vals):
                cur = idx == len(vals) - 1
                bh = chart_h * (v / m_val) * reveal
                bl = chart_x + idx * (bw + b_gap)
                ui.draw_rect(
                    bl,
                    chart_bottom - bh,
                    bw,
                    max(1.0, bh),
                    theme.MAGENTA if cur else accent,
                    0.95 if cur else 0.42,
                )
                if cur:
                    ui.draw_rect(
                        bl,
                        chart_bottom - bh,
                        bw,
                        max(1.0, theme.scaled(2, scale)),
                        theme.TEXT,
                        0.7,
                    )
            ui.draw_rect(
                chart_x,
                chart_bottom,
                chart_w,
                max(1.0, theme.scaled(1, scale)),
                theme.PANEL_LIGHT,
                0.9,
            )
            ui.draw_text(
                "ANTIGUAS",
                chart_x,
                chart_bottom + theme.scaled(6, scale),
                lbl_sz,
                theme.DIM,
                0.9,
            )
            ui.draw_text(
                "AHORA",
                chart_x + chart_w,
                chart_bottom + theme.scaled(6, scale),
                lbl_sz,
                theme.MAGENTA,
                0.95,
                True,
                "right",
            )
            delta = int(stats.points) - int(round(avg))
            ui.draw_text(
                f"{delta:+d} PTS VS MEDIA",
                chart_x + chart_w,
                hist_y + theme.scaled(40, scale),
                lbl_sz,
                theme.SUCCESS if delta >= 0 else theme.DANGER,
                0.95,
                True,
                "right",
            )
        else:
            widgets.shadow_text(
                ui,
                "SIN PARTIDAS PREVIAS EN ESTE MODO",
                left_x + left_w / 2,
                chart_top + chart_h * 0.34,
                theme.font("body", scale),
                theme.MUTED,
                0.95,
                True,
                "center",
            )
            ui.draw_text(
                "ESTA PARTIDA ES LA PRIMERA DEL HISTORIAL",
                left_x + left_w / 2,
                chart_top + chart_h * 0.56,
                lbl_sz,
                theme.DIM,
                0.9,
                False,
                "center",
            )
            ui.draw_rect(
                chart_x,
                chart_bottom,
                chart_w,
                max(1.0, theme.scaled(1, scale)),
                theme.PANEL_LIGHT,
                0.9,
            )
        widgets.draw_section_header(
            ui,
            right_x + theme.scaled(18, scale),
            hist_y + theme.scaled(14, scale),
            right_w - theme.scaled(36, scale),
            "INDICADORES",
            scale,
            theme.MAGENTA,
        )
        ind_x = right_x + theme.scaled(18, scale)
        ind_w = right_w - theme.scaled(36, scale)
        ry = hist_y + theme.scaled(48, scale)
        pts_ratio = (
            stats.points / max(record.best_points, stats.points)
            if record and record.best_points > 0
            else 0.0
        )
        pts_val = (
            f"{stats.points}/{record.best_points}"
            if record and record.best_points > 0
            else "—"
        )
        cmb_ratio = (
            stats.max_combo / max(record.best_combo, stats.max_combo)
            if record and record.best_combo > 0
            else 0.0
        )
        cmb_val = (
            f"×{stats.max_combo}/{record.best_combo}"
            if record and record.best_combo > 0
            else f"×{stats.max_combo}"
        )
        indicators = (
            (
                "PRECISIÓN",
                f"{stats.accuracy:.1f}%",
                stats.accuracy / 100.0,
                theme.MAGENTA,
            ),
            ("PUNTOS VS RÉCORD", pts_val, pts_ratio, accent),
            ("COMBO VS MEJOR", cmb_val, cmb_ratio, theme.MAGENTA),
        )
        for lbl, val, ratio, col in indicators:
            ui.draw_text(lbl, ind_x, ry, lbl_sz, theme.DIM, 0.95)
            ui.draw_text(
                val,
                ind_x + ind_w,
                ry,
                theme.font("caption", scale),
                col,
                0.95,
                True,
                "right",
            )
            widgets.draw_progress_bar(
                ui,
                ind_x,
                ry + theme.scaled(15, scale),
                ind_w,
                theme.scaled(5, scale),
                ratio * reveal,
                scale,
                col,
                1.0,
            )
            ry += theme.scaled(34, scale)
        mode_metrics = list(getattr(mode, "metrics", ())) if mode else []
        if mode_metrics:
            ui.draw_text(
                "MÉTRICAS DEL MODO",
                ind_x,
                hist_y + theme.scaled(152, scale),
                lbl_sz,
                accent,
                0.95,
                True,
            )
            joined = "  ·  ".join((f"{lbl} {val}" for lbl, val in mode_metrics))
            lines = widgets.wrap_text(
                ui, joined, ind_w, theme.font("micro", scale), False, 3
            )
            ly = hist_y + theme.scaled(166, scale)
            for line in lines:
                ui.draw_text(
                    line, ind_x, ly, theme.font("micro", scale), theme.MUTED, 0.92
                )
                ly += theme.scaled(13, scale)
        for idx, (btn, rect) in enumerate(zip(self.buttons, option_rects)):
            selected = idx == self.selected
            state = (
                widgets.HOVER if btn.state == widgets.NORMAL and selected else btn.state
            )
            col = theme.MAGENTA if btn.key in ("repeat", "exit") else theme.CYAN
            var = (
                widgets.PRIMARY
                if btn.key == "repeat"
                else widgets.DANGER
                if btn.key == "exit"
                else widgets.SECONDARY
            )
            widgets.draw_focus_glow(ui, rect, col, self._hover[idx].value, scale)
            widgets.draw_button(
                ui,
                rect,
                btn.label,
                state,
                scale,
                col,
                var,
                self._hover[idx].value,
                "left",
                True,
                "",
                theme.font("body", scale),
            )
        hint = "FLECHAS NAVEGAR   ·   ENTER SELECCIONAR   ·   ESC MENÚ"
        ui.draw_text(
            hint,
            x + panel_w / 2,
            y + panel_h - theme.scaled(28, scale),
            theme.fit_size(
                ui, hint, "caption", scale, panel_w - theme.scaled(88, scale)
            ),
            theme.DIM,
            0.95,
            False,
            "center",
        )

    def _draw_rank_card(
        self,
        ui: UIRenderer,
        x: float,
        y: float,
        w: float,
        h: float,
        scale: float,
        rank: RankEvaluation,
        reveal: float,
        seconds: float,
    ) -> None:
        col = rank.color
        pulse = widgets.pulse(seconds, 2.8, 0.42, 0.85) if rank.tier >= 4 else 0.42
        widgets.draw_panel(
            ui,
            x,
            y,
            w,
            h,
            scale,
            col,
            0.62,
            pulse,
            True,
            rank.tier >= 3,
        )
        ui.draw_text(
            "RANGO // MEDALLA",
            x + theme.scaled(16, scale),
            y + theme.scaled(12, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.95,
        )
        ui.draw_text(
            f"ÍNDICE {rank.rating:.0f}",
            x + w - theme.scaled(16, scale),
            y + theme.scaled(12, scale),
            theme.font("micro", scale),
            col,
            0.95,
            True,
            "right",
        )
        # Draw geometric hexagonal/diamond medal emblem on the left of the rank card
        cx = x + theme.scaled(52, scale)
        cy = y + theme.scaled(78, scale)
        outer_r = theme.scaled(28, scale) * (0.65 + 0.35 * reveal)
        inner_r = outer_r * 0.62
        sides = 6 if rank.tier < 4 else 8
        rot = seconds * 0.45 if rank.tier >= 4 else -math.pi * 0.5
        for idx in range(sides):
            a0 = rot + math.tau * idx / sides
            a1 = rot + math.tau * (idx + 1) / sides
            ui.draw_line(
                cx + math.cos(a0) * outer_r,
                cy + math.sin(a0) * outer_r,
                cx + math.cos(a1) * outer_r,
                cy + math.sin(a1) * outer_r,
                col,
                max(1.5, theme.scaled(2.4, scale)),
                0.95,
            )
            ui.draw_line(
                cx + math.cos(a0) * inner_r,
                cy + math.sin(a0) * inner_r,
                cx + math.cos(a1) * inner_r,
                cy + math.sin(a1) * inner_r,
                theme.WHITE,
                max(1.0, theme.scaled(1.4, scale)),
                0.65,
            )
        # Center Roman/tier numeral inside emblem
        romans = ("I", "II", "III", "IV", "V", "★")
        widgets.shadow_text(
            ui,
            romans[min(rank.tier, len(romans) - 1)],
            cx,
            cy - theme.scaled(9, scale),
            theme.font("subtitle", scale),
            col,
            1.0,
            True,
            "center",
        )
        tx = x + theme.scaled(94, scale)
        avail_w = max(40.0, w - theme.scaled(110, scale))
        lbl_sz = theme.fit_size(ui, rank.label, "heading", scale, avail_w, True)
        widgets.shadow_text(
            ui,
            rank.label,
            tx,
            y + theme.scaled(42, scale),
            lbl_sz,
            col,
            1.0,
            True,
        )
        tag_sz = theme.fit_size(ui, rank.tagline, "micro", scale, avail_w)
        ui.draw_text(
            rank.tagline,
            tx,
            y + theme.scaled(82, scale),
            tag_sz,
            theme.MUTED,
            0.95,
        )
        stars = "★ " * (rank.tier + 1) + "☆ " * max(0, 5 - rank.tier)
        ui.draw_text(
            stars.strip(),
            tx,
            y + theme.scaled(100, scale),
            theme.font("caption", scale),
            col,
            0.95,
            True,
        )
        bx = x + theme.scaled(16, scale)
        bw = w - theme.scaled(32, scale)
        widgets.draw_progress_bar(
            ui,
            bx,
            y + h - theme.scaled(42, scale),
            bw,
            theme.scaled(6, scale),
            rank.progress_to_next * reveal,
            scale,
            col,
            1.0,
        )
        next_txt = (
            f"SIGUIENTE: {rank.next_label} ({int(round(rank.progress_to_next * 100.0))}%)"
            if rank.next_label
            else "RANGO MÁXIMO ALCANZADO"
        )
        ui.draw_text(
            next_txt,
            bx,
            y + h - theme.scaled(26, scale),
            theme.fit_size(ui, next_txt, "micro", scale, bw, True),
            col if not rank.next_label else theme.MUTED,
            0.95,
            not bool(rank.next_label),
        )

    def _option_rects(
        self, width: int, height: int, panel_bottom: float | None = None
    ) -> list[pygame.Rect]:
        scale = theme.ui_scale(width, height)
        panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
        panel_h = min(height - theme.scaled(30, scale), theme.scaled(900, scale))
        x, y = ((width - panel_w) / 2, (height - panel_h) / 2)
        bottom = panel_bottom if panel_bottom is not None else y + panel_h
        gap = theme.scaled(10, scale)
        item_w = int((panel_w - theme.scaled(88, scale) - gap) / 2)
        item_h = theme.scaled(54, scale)
        top = int(bottom - theme.scaled(36, scale) - 2 * item_h - gap)
        return [
            pygame.Rect(
                int(x + theme.scaled(44, scale) + idx % 2 * (item_w + gap)),
                top + idx // 2 * (item_h + gap),
                item_w,
                item_h,
            )
            for idx in range(len(self.OPTIONS))
        ]
