from __future__ import annotations

import pygame
from gameplay.difficulty import difficulty_label

from config.defaults import OPTIONAL_OBJECTIVES, Settings
from gameplay.objectives import objective_spec
from graphics.ui_renderer import UIRenderer
from modes.registry import mode_entries
from ui import theme, widgets
from ui.animation import AnimatedValue
from ui.widgets import Button


class ModeSelectionMenu:
    ACTIONS = (
        (
            "start",
            "INICIAR ENTRENAMIENTO",
            "Empieza la cuenta atrás con el modo seleccionado.",
        ),
        (
            "setup",
            "CONFIGURAR PARTIDA",
            "Ajusta duración, límite de errores, dificultad y puntuación.",
        ),
        ("back", "VOLVER AL MENÚ", "Regresa al menú principal sin iniciar partida."),
    )

    def __init__(self, settings: Settings, records=None) -> None:
        self.settings = settings
        self.records = records
        self.entries = mode_entries()
        self.selected_mode = next(
            (i for i, e in enumerate(self.entries) if e.key == settings.modes.selected),
            0,
        )
        self.selected_action = 0
        self.focus = "cards"
        self.cards = [Button(e.key, e.label, e.tagline) for e in self.entries]
        self.actions = [Button(key, label, desc) for key, label, desc in self.ACTIONS]
        self._card_hover = [AnimatedValue(0.0, 16.0) for _ in self.entries]
        self._action_hover = [AnimatedValue(0.0, 18.0) for _ in self.ACTIONS]
        self._obj_hover = AnimatedValue(0.0, 18.0)
        self._obj_pressed = False
        self._reveal = AnimatedValue(0.0, 8.0)

    @property
    def selected(self) -> int:
        if self.focus == "cards":
            return self.selected_mode
        if self.focus == "objective":
            return 20
        return self.selected_action + 10

    def _cycle_objective(self, direction: int = 1) -> None:
        cur = self.settings.match.optional_objective
        idx = (
            OPTIONAL_OBJECTIVES.index(cur)
            if cur in OPTIONAL_OBJECTIVES
            else 0
        )
        self.settings.match.optional_objective = OPTIONAL_OBJECTIVES[
            (idx + direction) % len(OPTIONAL_OBJECTIVES)
        ]

    def _select_mode(self, index: int) -> None:
        self.selected_mode = index % len(self.entries)
        self.settings.modes.selected = self.entries[self.selected_mode].key

    def sync_from_settings(self) -> None:
        self._select_mode(
            next(
                (
                    i
                    for i, e in enumerate(self.entries)
                    if e.key == self.settings.modes.selected
                ),
                0,
            )
        )

    def update(self, inp, width: int, height: int) -> str | None:
        for idx, (card, rect) in enumerate(
            zip(self.cards, self._card_rects(width, height))
        ):
            card.poll(inp, rect)
            if card.hovered:
                self.focus = "cards"
                self._select_mode(idx)
            if card.activated(inp, rect):
                self.focus = "cards"
                self._select_mode(idx)
                return None
        for idx, (btn, rect) in enumerate(
            zip(self.actions, self._action_rects(width, height))
        ):
            btn.poll(inp, rect)
            if btn.hovered:
                self.focus = "actions"
                self.selected_action = idx
            if btn.activated(inp, rect):
                return btn.key
        obj_rect = self._objective_rect(width, height)
        if obj_rect.collidepoint(inp.mouse_position):
            self.focus = "objective"
            if inp.mouse_clicked(1):
                self._obj_pressed = True
            if inp.mouse_released(1) and self._obj_pressed:
                self._obj_pressed = False
                step = -1 if inp.mouse_position[0] < obj_rect.centerx else 1
                self._cycle_objective(step)
        elif not inp.mouse_is_held(1):
            self._obj_pressed = False
        if inp.was_pressed(pygame.K_o):
            self.focus = "objective"
            self._cycle_objective(1)
        elif inp.was_pressed(pygame.K_TAB):
            order = ("cards", "actions", "objective")
            self.focus = order[(order.index(self.focus) + 1) % len(order)] if self.focus in order else "cards"
        elif inp.was_pressed(pygame.K_UP) or inp.was_pressed(pygame.K_w):
            self.focus = "actions" if self.focus == "objective" else "cards"
        elif inp.was_pressed(pygame.K_DOWN) or inp.was_pressed(pygame.K_s):
            self.focus = "objective" if self.focus == "actions" else "actions"
        left = inp.was_pressed(pygame.K_LEFT) or inp.was_pressed(pygame.K_a)
        right = inp.was_pressed(pygame.K_RIGHT) or inp.was_pressed(pygame.K_d)
        if self.focus == "cards":
            if left:
                self._select_mode(self.selected_mode - 1)
            elif right:
                self._select_mode(self.selected_mode + 1)
        elif self.focus == "objective":
            if left:
                self._cycle_objective(-1)
            elif right:
                self._cycle_objective(1)
        elif left:
            self.selected_action = (self.selected_action - 1) % len(self.ACTIONS)
        elif right:
            self.selected_action = (self.selected_action + 1) % len(self.ACTIONS)
        for idx in range(len(self.entries)):
            if inp.was_pressed(pygame.K_1 + idx):
                self.focus = "cards"
                self._select_mode(idx)
        if inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER):
            if self.focus == "objective":
                self._cycle_objective(1)
                return None
            return (
                "start"
                if self.focus == "cards"
                else self.ACTIONS[self.selected_action][0]
            )
        if inp.was_pressed(pygame.K_ESCAPE):
            return "back"
        return None

    def _card_rects(self, width: int, height: int) -> list[pygame.Rect]:
        scale = theme.ui_scale(width, height)
        margin = theme.scaled(80, scale)
        gap = theme.scaled(20, scale)
        card_w = (width - 2 * margin - 3 * gap) / 4
        card_h = min(theme.scaled(392, scale), height * 0.46)
        y = theme.scaled(216, scale)
        return [
            pygame.Rect(
                int(margin + i * (card_w + gap)), int(y), int(card_w), int(card_h)
            )
            for i in range(len(self.entries))
        ]

    def _action_rects(self, width: int, height: int) -> list[pygame.Rect]:
        scale = theme.ui_scale(width, height)
        card_bottom = max((r.bottom for r in self._card_rects(width, height)))
        total_w = theme.scaled(880, scale)
        gap = theme.scaled(16, scale)
        btn_w = (total_w - gap * (len(self.ACTIONS) - 1)) / len(self.ACTIONS)
        btn_h = theme.scaled(54, scale)
        y = int(card_bottom + theme.scaled(26, scale))
        x = (width - total_w) / 2
        return [
            pygame.Rect(int(x + i * (btn_w + gap)), y, int(btn_w), int(btn_h))
            for i in range(len(self.ACTIONS))
        ]

    def _objective_rect(self, width: int, height: int) -> pygame.Rect:
        scale = theme.ui_scale(width, height)
        act_bottom = max((r.bottom for r in self._action_rects(width, height)))
        pw = int(theme.scaled(880, scale))
        ph = int(theme.scaled(82, scale))
        x = int((width - pw) / 2)
        y = int(act_bottom + theme.scaled(18, scale))
        return pygame.Rect(x, y, pw, ph)

    def _duration_for(self, key: str) -> int:
        return (
            int(self.settings.modes.speed.duration)
            if key == "speed"
            else int(self.settings.match.duration_seconds)
        )

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        seconds: float = 0.0,
        dt: float = 0.0,
    ) -> None:
        scale = theme.ui_scale(width, height)
        self._reveal.update(dt)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.92)
        widgets.draw_animated_backdrop(ui, width, height, seconds, theme.CYAN, 0.55)
        widgets.draw_vignette(ui, width, height, 0.16)
        ui.draw_rect(0, 0, width, theme.scaled(3, scale), theme.CYAN, 0.45)
        ui.draw_rect(
            theme.scaled(80, scale),
            0,
            theme.scaled(2, scale),
            height,
            theme.MAGENTA,
            0.32,
        )
        margin = theme.scaled(80, scale)
        widgets.draw_badge(
            ui,
            margin,
            theme.scaled(48, scale),
            "ENTRENAMIENTO // PERFILES",
            scale,
            theme.CYAN,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "SELECCIÓN DE MODO",
            margin,
            theme.scaled(76, scale),
            theme.font("title", scale),
            theme.TEXT,
            1.0,
            True,
        )
        ui.draw_text(
            "CUATRO PERFILES DE PUNTERÍA · MISMA CONFIGURACIÓN GLOBAL, REGLAS DISTINTAS",
            margin,
            theme.scaled(132, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
        )
        widgets.draw_divider(
            ui,
            margin,
            theme.scaled(164, scale),
            width - 2 * margin,
            scale,
            theme.PANEL_LIGHT,
            0.9,
        )
        max_err = int(self.settings.match.max_errors)
        err_badge = (
            "SIN LÍMITE ERR."
            if max_err < 0
            else f"MÁX. {max_err} ERRORES"
        )
        ui.draw_text(
            f"PERFIL {difficulty_label(self.settings.difficulty)}  ·  {err_badge}  ·  RETÍCULA {self.settings.crosshair.color.upper()}",
            width - margin,
            theme.scaled(172, scale),
            theme.font("caption", scale),
            theme.CYAN,
            0.95,
            True,
            "right",
        )
        card_rects = self._card_rects(width, height)
        for idx, (entry, rect) in enumerate(zip(self.entries, card_rects)):
            selected = idx == self.selected_mode
            state = (
                widgets.HOVER
                if self.cards[idx].state == widgets.NORMAL and selected
                else self.cards[idx].state
            )
            active = state in (widgets.HOVER, widgets.PRESSED)
            self._card_hover[idx].set_target(1.0 if active or selected else 0.0)
            hover = self._card_hover[idx].update(dt)
            accent = theme.MODE_ACCENTS.get(entry.key, theme.CYAN)
            if selected:
                widgets.draw_focus_glow(ui, rect, accent, hover, scale)
            ui.draw_rect(
                rect.x, rect.y, rect.width, rect.height, accent, 0.04 + 0.11 * hover
            )
            ui.draw_rect_outline(
                rect.x, rect.y, rect.width, rect.height, accent, 1, 0.28 + 0.5 * hover
            )
            ui.draw_rect(
                rect.x,
                rect.y,
                rect.width,
                theme.scaled(4, scale),
                accent,
                0.4 + 0.55 * hover,
            )
            widgets.draw_corner_brackets(
                ui,
                rect.x,
                rect.y,
                rect.width,
                rect.height,
                theme.scaled(13, scale),
                accent,
                0.38 + 0.4 * hover,
                max(1, theme.scaled(2, scale)),
            )
            ui.draw_text(
                f"0{idx + 1}",
                rect.x + theme.scaled(18, scale),
                rect.y + theme.scaled(15, scale),
                theme.font("caption", scale),
                accent,
                0.95,
                True,
            )
            badge_text = "SELECCIONADO" if selected else "MODO"
            badge_x = rect.x + rect.width - theme.scaled(118, scale)
            widgets.draw_badge(
                ui,
                badge_x,
                rect.y + theme.scaled(14, scale),
                badge_text,
                scale,
                accent if selected else theme.DIM,
                filled=selected,
                alpha=0.95,
            )
            widgets.draw_mode_glyph(
                ui,
                rect.x + theme.scaled(18, scale),
                rect.y + theme.scaled(42, scale),
                theme.scaled(40, scale),
                entry.key,
                accent,
                0.92,
                seconds,
            )
            widgets.shadow_text(
                ui,
                entry.label,
                rect.x + theme.scaled(18, scale),
                rect.y + theme.scaled(94, scale),
                theme.font("heading", scale),
                theme.TEXT,
                1.0 if selected else 0.84,
                True,
            )
            ui.draw_rect(
                rect.x + theme.scaled(18, scale),
                rect.y + theme.scaled(132, scale),
                theme.scaled(54, scale),
                theme.scaled(2, scale),
                accent,
                0.85,
            )
            tagline_lines = widgets.wrap_text(
                ui,
                entry.tagline,
                rect.width - theme.scaled(36, scale),
                theme.font("caption", scale),
                max_lines=3,
            )
            ty = rect.y + theme.scaled(146, scale)
            for line in tagline_lines:
                ui.draw_text(
                    line,
                    rect.x + theme.scaled(18, scale),
                    ty,
                    theme.font("caption", scale),
                    theme.MUTED,
                    0.95,
                )
                ty += theme.scaled(17, scale)
            info_y = rect.y + rect.height - theme.scaled(168, scale)
            widgets.draw_divider(
                ui,
                rect.x + theme.scaled(18, scale),
                info_y - theme.scaled(10, scale),
                rect.width - theme.scaled(36, scale),
                scale,
                theme.PANEL_LIGHT,
                0.8,
            )
            rec = self._record_for(entry.key)
            dur_txt = (
                f"{self._duration_for(entry.key)} S · MÁX {max_err} ERR"
                if max_err >= 0
                else f"{self._duration_for(entry.key)} S"
            )
            info = (
                ("DURACIÓN", dur_txt),
                ("DIFICULTAD", difficulty_label(self.settings.difficulty)),
                (
                    "RÉCORD",
                    f"{rec.best_points} PTS" if rec and rec.best_points > 0 else "—",
                ),
                (
                    "PRECISIÓN",
                    f"{rec.best_accuracy:.1f}%"
                    if rec and rec.best_accuracy > 0
                    else "—",
                ),
                ("COMBO", f"×{rec.best_combo}" if rec and rec.best_combo > 0 else "—"),
                (
                    "REACCIÓN",
                    f"{rec.best_reaction * 1000.0:.0f} MS"
                    if rec and rec.best_reaction > 0
                    else "—",
                ),
            )
            for row, (lbl, val) in enumerate(info):
                ry = info_y + row * theme.scaled(23, scale)
                ui.draw_text(
                    lbl,
                    rect.x + theme.scaled(18, scale),
                    ry,
                    theme.font("micro", scale),
                    theme.DIM,
                    0.95,
                )
                ui.draw_text(
                    val,
                    rect.x + rect.width - theme.scaled(18, scale),
                    ry,
                    theme.font("caption", scale),
                    theme.TEXT,
                    1.0,
                    True,
                    "right",
                )
        action_rects = self._action_rects(width, height)
        for idx, (btn, rect) in enumerate(zip(self.actions, action_rects)):
            selected = self.focus == "actions" and idx == self.selected_action
            state = (
                widgets.HOVER if btn.state == widgets.NORMAL and selected else btn.state
            )
            active = state in (widgets.HOVER, widgets.PRESSED)
            self._action_hover[idx].set_target(1.0 if active else 0.0)
            hover = self._action_hover[idx].update(dt)
            accent = (
                theme.CYAN
                if btn.key == "start"
                else theme.MAGENTA
                if btn.key == "back"
                else theme.BLUE
            )
            variant = widgets.PRIMARY if btn.key == "start" else widgets.SECONDARY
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
        obj_rect = self._objective_rect(width, height)
        obj_focused = self.focus == "objective"
        self._obj_hover.set_target(1.0 if obj_focused else 0.0)
        obj_hov = self._obj_hover.update(dt)
        spec = objective_spec(self.settings.match.optional_objective)
        obj_accent = theme.GOLD if spec.key != "none" else theme.DIM
        if obj_focused:
            widgets.draw_focus_glow(ui, obj_rect, theme.GOLD, obj_hov, scale)
        widgets.draw_panel(
            ui,
            obj_rect.x,
            obj_rect.y,
            obj_rect.width,
            obj_rect.height,
            scale,
            accent=obj_accent,
            fill_alpha=0.68 + 0.16 * obj_hov,
            border_alpha=0.34 + 0.42 * obj_hov,
            brackets=obj_focused,
        )
        ui.draw_text(
            "OBJETIVO OPCIONAL // RECOMPENSA   (TECLA O / CLIC PARA CAMBIAR)",
            obj_rect.x + theme.scaled(18, scale),
            obj_rect.y + theme.scaled(10, scale),
            theme.font("micro", scale),
            theme.GOLD if spec.key != "none" else theme.MUTED,
            0.95,
            True,
        )
        ui.draw_text(
            f"‹   {spec.label}   ›",
            obj_rect.right - theme.scaled(18, scale),
            obj_rect.y + theme.scaled(8, scale),
            theme.font("body", scale),
            theme.GOLD if spec.key != "none" else theme.MUTED,
            1.0,
            True,
            "right",
        )
        desc_line = (
            f"{spec.goal_desc}   →   {spec.reward_desc}"
            if spec.key != "none"
            else spec.reward_desc
        )
        ui.draw_text(
            desc_line,
            obj_rect.x + theme.scaled(18, scale),
            obj_rect.y + theme.scaled(36, scale),
            theme.fit_size(
                ui,
                desc_line,
                "caption",
                scale,
                obj_rect.width - theme.scaled(36, scale),
            ),
            theme.TEXT if spec.key != "none" else theme.DIM,
            0.95,
        )
        selected_entry = self.entries[self.selected_mode]
        widgets.shadow_text(
            ui,
            selected_entry.objective,
            width / 2,
            obj_rect.bottom + theme.scaled(14, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
            align="center",
        )
        ui.draw_text(
            "← → ELEGIR   ·   ↑ ↓ / TAB SECCIÓN   ·   O CAMBIAR RECOMPENSA   ·   ENTER CONFIRMAR   ·   ESC VOLVER",
            width / 2,
            height - theme.scaled(28, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.95,
            align="center",
        )

    def _record_for(self, key: str):
        return (
            self.records.for_mode(key, self.settings.difficulty.preset)
            if self.records
            else None
        )
