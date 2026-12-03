from __future__ import annotations

from datetime import datetime

import pygame

from config.defaults import (
    DIFFICULTY_LABELS,
    DIFFICULTY_PRESETS,
    TRAINING_MODE_LABELS,
    TRAINING_MODES,
)
from graphics.ui_renderer import UIRenderer
from storage.database import RecordStore
from ui import theme, widgets
from ui.animation import AnimatedValue
from ui.widgets import Button


def _panel_bounds(width: int, height: int) -> tuple[float, float, float, float, float]:
    scale = theme.ui_scale(width, height)
    panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
    panel_h = min(height - theme.scaled(30, scale), theme.scaled(840, scale))
    x = (width - panel_w) / 2
    y = (height - panel_h) / 2
    return (scale, x, y, panel_w, panel_h)


class StatisticsMenu:
    ACTIONS = (
        ("training", "IR A ENTRENAMIENTO", "Abre la selección de los cuatro modos."),
        ("back", "VOLVER AL MENÚ", "Regresa al menú principal."),
    )
    PAGES = ("RESUMEN GENERAL", "RÉCORDS POR MODO Y DIFICULTAD")

    def __init__(self, records: RecordStore) -> None:
        self.records = records
        self.selected = 0
        self.page = 0
        self.buttons = [Button(key, label, desc) for key, label, desc in self.ACTIONS]
        self._hover = [AnimatedValue(0.0, 18.0) for _ in self.ACTIONS]
        self._page_reveal = AnimatedValue(1.0, 9.0)
        self._chart_reveal = AnimatedValue(0.0, 5.0)
        self._page_ref = self.page

    def update(self, inp, width: int, height: int) -> str | None:
        if inp.was_pressed(pygame.K_TAB) or inp.was_pressed(pygame.K_e):
            self.page = (self.page + 1) % len(self.PAGES)
        elif inp.was_pressed(pygame.K_q):
            self.page = (self.page - 1) % len(self.PAGES)
        nav = 0
        if any(
            (
                inp.was_pressed(k)
                for k in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w)
            )
        ):
            nav -= 1
        if any(
            (
                inp.was_pressed(k)
                for k in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_s)
            )
        ):
            nav += 1
        if nav != 0:
            self.selected = (self.selected + nav) % len(self.ACTIONS)
        for idx, rect in enumerate(self._tab_rects(width, height)):
            if rect.collidepoint(inp.mouse_position) and inp.mouse_clicked(1):
                self.page = idx
        for idx, (button, rect) in enumerate(
            zip(self.buttons, self._action_rects(width, height))
        ):
            button.poll(inp, rect)
            if button.hovered:
                self.selected = idx
            if button.activated(inp, rect):
                return button.key
        if inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER):
            return self.ACTIONS[self.selected][0]
        if inp.was_pressed(pygame.K_ESCAPE):
            return "back"
        return None

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        seconds: float = 0.0,
        dt: float = 0.0,
    ) -> None:
        scale, x, y, panel_w, panel_h = _panel_bounds(width, height)
        if self.page != self._page_ref:
            self._page_ref = self.page
            self._page_reveal.snap(0.0)
            self._chart_reveal.snap(0.0)
        self._page_reveal.update(dt)
        self._chart_reveal.update(dt)
        page_reveal = theme.ease_out_cubic(self._page_reveal.value)
        content_offset = (1.0 - page_reveal) * theme.scaled(12, scale)
        for idx in range(len(self.ACTIONS)):
            active = idx == self.selected or self.buttons[idx].hovered
            self._hover[idx].set_target(1.0 if active else 0.0)
            self._hover[idx].update(dt)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.94)
        widgets.draw_animated_backdrop(ui, width, height, seconds, theme.MAGENTA, 0.8)
        widgets.draw_vignette(ui, width, height, 0.22)
        widgets.draw_panel(
            ui,
            x,
            y,
            panel_w,
            panel_h,
            scale,
            theme.MAGENTA,
            0.97,
            0.38,
            True,
            True,
            0.6,
        )
        widgets.draw_badge(
            ui,
            x + theme.scaled(42, scale),
            y + theme.scaled(20, scale),
            "ARCHIVO // TELEMETRÍA",
            scale,
            theme.MAGENTA,
            True,
        )
        widgets.shadow_text(
            ui,
            "ESTADÍSTICAS",
            x + theme.scaled(42, scale),
            y + theme.scaled(48, scale),
            theme.font("title", scale),
            theme.TEXT,
            1.0,
            True,
        )
        widgets.shadow_text(
            ui,
            "RENDIMIENTO AGREGADO · EVOLUCIÓN · RÉCORDS",
            x + panel_w - theme.scaled(42, scale),
            y + theme.scaled(56, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
            True,
            "right",
        )
        ui.draw_text(
            "HISTORIAL LOCAL · SQLITE · RÉCORDS INDEPENDIENTES POR MODO Y DIFICULTAD",
            x + theme.scaled(44, scale),
            y + theme.scaled(94, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
        )
        widgets.draw_divider(
            ui,
            x + theme.scaled(42, scale),
            y + theme.scaled(114, scale),
            panel_w - theme.scaled(84, scale),
            scale,
            theme.PANEL_LIGHT,
            0.9,
        )
        self._render_tabs(ui, width, height, scale)
        if self.page == 0:
            self._render_summary(ui, scale, x, y, panel_w, content_offset)
        else:
            self._render_records(ui, scale, x, y, panel_w, content_offset)
        for idx, (button, rect) in enumerate(
            zip(self.buttons, self._action_rects(width, height))
        ):
            state = (
                widgets.HOVER
                if button.state == widgets.NORMAL and idx == self.selected
                else button.state
            )
            color = theme.CYAN if button.key == "training" else theme.MAGENTA
            variant = widgets.PRIMARY if button.key == "training" else widgets.SECONDARY
            widgets.draw_focus_glow(ui, rect, color, self._hover[idx].value, scale)
            widgets.draw_button(
                ui,
                rect,
                button.label,
                state,
                scale,
                color,
                variant,
                self._hover[idx].value,
                "center",
                True,
                "",
                theme.font("body", scale),
            )
        hint = "TAB / Q E CAMBIAR VISTA   ·   FLECHAS NAVEGAR   ·   ENTER CONFIRMAR   ·   ESC VOLVER"
        hint_size = theme.fit_size(
            ui, hint, "caption", scale, panel_w - theme.scaled(84, scale)
        )
        ui.draw_text(
            hint,
            x + panel_w / 2,
            y + panel_h - theme.scaled(24, scale),
            hint_size,
            theme.DIM,
            0.95,
            False,
            "center",
        )

    def _render_tabs(
        self, ui: UIRenderer, width: int, height: int, scale: float
    ) -> None:
        for idx, (label, rect) in enumerate(
            zip(self.PAGES, self._tab_rects(width, height))
        ):
            active = idx == self.page
            color = theme.CYAN if active else theme.MUTED
            if active:
                ui.draw_rect(rect.x, rect.y, rect.width, rect.height, color, 0.09)
            ui.draw_rect_outline(
                rect.x,
                rect.y,
                rect.width,
                rect.height,
                color,
                1,
                0.45 if active else 0.16,
            )
            ui.draw_text(
                f"0{idx + 1}",
                rect.x + theme.scaled(12, scale),
                rect.y + theme.scaled(7, scale),
                theme.font("micro", scale),
                color,
                0.95,
                True,
            )
            ui.draw_text(
                label,
                rect.x + theme.scaled(38, scale),
                rect.y + theme.scaled(7, scale),
                theme.font("label", scale),
                color,
                1.0,
                True,
            )
            bar_h = max(1.0, theme.scaled(2, scale))
            ui.draw_rect(
                rect.x,
                rect.y + rect.height - bar_h,
                rect.width,
                bar_h,
                color,
                0.9 if active else 0.2,
            )

    def _render_summary(
        self,
        ui: UIRenderer,
        scale: float,
        x: float,
        y: float,
        panel_w: float,
        offset: float,
    ) -> None:
        stats = self.records.general_stats()
        total_matches = stats.total_matches or self.records.total_plays()
        boxes = (
            ("PARTIDAS TOTALES", f"{total_matches}", theme.CYAN),
            ("TIEMPO TOTAL", _format_duration(stats.total_time), theme.BLUE),
            ("DISPAROS", f"{stats.total_shots}", theme.CYAN),
            ("IMPACTOS", f"{stats.total_hits}", theme.SUCCESS),
            (
                "PRECISIÓN MEDIA",
                f"{stats.average_accuracy:.1f}%" if total_matches else "—",
                theme.MAGENTA,
            ),
            (
                "MEJOR PUNTUACIÓN",
                f"{stats.best_score} PTS" if stats.best_score > 0 else "—",
                theme.MAGENTA,
            ),
            ("MODO MÁS JUGADO", stats.favorite_mode_label or "—", theme.VIOLET),
        )
        gap = theme.scaled(12, scale)
        box_w = (panel_w - theme.scaled(84, scale) - 3 * gap) / 4
        box_h = theme.scaled(66, scale)
        for idx, (lbl, val, col) in enumerate(boxes):
            bx = x + theme.scaled(42, scale) + idx % 4 * (box_w + gap)
            by = y + theme.scaled(162, scale) + offset + idx // 4 * (box_h + gap)
            vsize = theme.fit_size(
                ui, val, "subtitle", scale, box_w - theme.scaled(20, scale), True
            )
            widgets.draw_stat_box(
                ui, bx, by, box_w, box_h, scale, lbl, val, col, vsize, 0.92
            )
        mounts = self.records.score_evolution(24)
        header_y = y + theme.scaled(326, scale) + offset
        table_w = panel_w - theme.scaled(84, scale)
        widgets.draw_section_header(
            ui,
            x + theme.scaled(42, scale),
            header_y,
            table_w,
            "EVOLUCIÓN DE PUNTUACIONES",
            scale,
            theme.CYAN,
            "PUNTUACIÓN POR PARTIDA · DE LA MÁS ANTIGUA A LA MÁS RECIENTE",
            f"ÚLTIMAS {len(mounts)}" if mounts else "",
        )
        self._draw_evolution(
            ui,
            x + theme.scaled(42, scale),
            header_y + theme.scaled(46, scale),
            table_w,
            theme.scaled(144, scale),
            scale,
            mounts,
        )
        recent_y = y + theme.scaled(524, scale) + offset
        widgets.draw_section_header(
            ui,
            x + theme.scaled(42, scale),
            recent_y,
            table_w,
            "PARTIDAS RECIENTES",
            scale,
            theme.CYAN,
            right_text="ÚLTIMAS 5",
        )
        table_bottom = self._draw_recent(
            ui, x, recent_y + theme.scaled(26, scale), panel_w, scale
        )
        ui.draw_text(
            "EL HISTORIAL ES LOCAL Y SE ACTUALIZA AL TERMINAR CADA PARTIDA.",
            x + theme.scaled(42, scale),
            table_bottom + theme.scaled(12, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.9,
        )

    def _draw_evolution(
        self,
        ui: UIRenderer,
        x: float,
        y: float,
        width: float,
        height: float,
        scale: float,
        runs,
    ) -> None:
        widgets.draw_panel(
            ui, x, y, width, height, scale, theme.CYAN, 0.24, 0.2, False, False
        )
        if not runs:
            widgets.shadow_text(
                ui,
                "SIN PARTIDAS REGISTRADAS",
                x + width / 2,
                y + height / 2 - theme.scaled(14, scale),
                theme.font("body", scale),
                theme.MAGENTA,
                0.92,
                True,
                "center",
            )
            ui.draw_text(
                "INICIA UN ENTRENAMIENTO PARA VER LA EVOLUCIÓN.",
                x + width / 2,
                y + height / 2 + theme.scaled(8, scale),
                theme.font("micro", scale),
                theme.MUTED,
                0.9,
                False,
                "center",
            )
            return
        reveal = self._chart_reveal.value
        left = x + theme.scaled(48, scale)
        right = x + width - theme.scaled(20, scale)
        top = y + theme.scaled(16, scale)
        bottom = y + height - theme.scaled(26, scale)
        maximum = max(1, max((r.points for r in runs)))
        for step in range(4):
            ratio = step / 3.0
            ly = bottom - (bottom - top) * ratio
            ui.draw_rect(left, ly, right - left, 1, theme.PANEL_LIGHT, 0.7)
            ui.draw_text(
                f"{int(round(maximum * ratio))}",
                left - theme.scaled(8, scale),
                ly - theme.scaled(7, scale),
                theme.font("micro", scale),
                theme.DIM,
                0.95,
                align="right",
            )
        pts: list[tuple[float, float]] = []
        for idx, r in enumerate(runs):
            rx = 0.5 if len(runs) == 1 else idx / (len(runs) - 1)
            pts.append(
                (
                    left + (right - left) * rx,
                    bottom - (bottom - top) * (r.points / maximum) * reveal,
                )
            )
        for px, py in pts:
            ui.draw_rect(
                px - theme.scaled(1, scale),
                py,
                max(1.0, theme.scaled(2, scale)),
                max(0.0, bottom - py),
                theme.CYAN,
                0.1,
            )
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            ui.draw_line(x1, y1, x2, y2, theme.CYAN, 2, 0.9)
        for idx, (px, py) in enumerate(pts):
            last = idx == len(pts) - 1
            sz = theme.scaled(5 if last else 3, scale)
            ui.draw_rect(
                px - sz / 2,
                py - sz / 2,
                sz,
                sz,
                theme.MAGENTA if last else theme.CYAN,
                1.0,
            )
        ui.draw_text(
            "PTS",
            x + theme.scaled(10, scale),
            y + theme.scaled(7, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.9,
        )
        ui.draw_text(
            f"{runs[-1].points} PTS · {_format_date(runs[-1].created_at)}",
            right,
            y + theme.scaled(7, scale),
            theme.font("micro", scale),
            theme.MUTED,
            0.9,
            align="right",
        )

    def _draw_recent(
        self, ui: UIRenderer, x: float, y: float, panel_w: float, scale: float
    ) -> float:
        runs = self.records.recent_runs(5)
        table_x = x + theme.scaled(42, scale)
        table_w = panel_w - theme.scaled(84, scale)
        if not runs:
            ui.draw_text(
                "TODAVÍA NO HAY PARTIDAS. LOS DATOS APARECERÁN AL TERMINAR LA PRIMERA.",
                table_x,
                y,
                theme.font("caption", scale),
                theme.MUTED,
                0.95,
            )
            return y + theme.scaled(18, scale)
        cols = (
            ("FECHA", 0.0, 0.19, "left"),
            ("MODO", 0.19, 0.23, "left"),
            ("DIFICULTAD", 0.42, 0.17, "left"),
            ("PUNTOS", 0.59, 0.15, "right"),
            ("PRECISIÓN", 0.74, 0.14, "right"),
            ("COMBO", 0.88, 0.12, "right"),
        )
        for lbl, start, _, align in cols:
            ui.draw_text(
                lbl,
                table_x + table_w * start,
                y,
                theme.font("micro", scale),
                theme.DIM,
                0.95,
                True,
                align,
            )
        widgets.draw_divider(
            ui,
            table_x,
            y + theme.scaled(16, scale),
            table_w,
            scale,
            theme.PANEL_LIGHT,
            0.7,
        )
        row_y = y + theme.scaled(24, scale)
        row_h = theme.scaled(26, scale)
        for idx, run in enumerate(runs):
            if idx % 2 == 0:
                ui.draw_rect(
                    table_x,
                    row_y - theme.scaled(4, scale),
                    table_w,
                    row_h - theme.scaled(2, scale),
                    theme.PANEL_LIGHT,
                    0.18,
                )
            values = (
                _format_date(run.created_at),
                run.mode_label or run.mode_key.upper(),
                run.difficulty_label or DIFFICULTY_LABELS.get(run.difficulty_key, "—"),
                f"{run.points} PTS",
                f"{run.accuracy:.1f}%" if run.shots > 0 else "—",
                f"×{run.max_combo}",
            )
            for val, (_, start, span, align) in zip(values, cols):
                tx = table_x + table_w * (start + span if align == "right" else start)
                color = theme.TEXT if align == "left" else theme.CYAN
                ui.draw_text(
                    str(val),
                    tx,
                    row_y,
                    theme.font("caption", scale),
                    color,
                    1.0,
                    align == "right",
                    align,
                )
            row_y += row_h
        return row_y

    def _render_records(
        self,
        ui: UIRenderer,
        scale: float,
        x: float,
        y: float,
        panel_w: float,
        offset: float,
    ) -> None:
        table_x = x + theme.scaled(42, scale)
        table_w = panel_w - theme.scaled(84, scale)
        header_y = y + theme.scaled(170, scale) + offset
        widgets.draw_section_header(
            ui,
            table_x,
            header_y,
            table_w,
            "MEJOR MARCA POR MODO Y DIFICULTAD",
            scale,
            theme.MAGENTA,
            "LOS DATOS MIGRADOS CONSERVAN SU HISTÓRICO",
        )
        table_y = header_y + theme.scaled(46, scale)
        cols = (
            ("MODO", 0.0, 0.18),
            ("DIFICULTAD", 0.18, 0.17),
            ("PARTIDAS", 0.35, 0.1),
            ("PUNTOS", 0.45, 0.14),
            ("PRECISIÓN", 0.59, 0.14),
            ("COMBO", 0.73, 0.1),
            ("REACCIÓN", 0.83, 0.17),
        )
        for lbl, start, span in cols:
            right = start >= 0.45
            tx = table_x + table_w * (start + span if right else start)
            ui.draw_text(
                lbl,
                tx,
                table_y,
                theme.font("micro", scale),
                theme.DIM,
                0.95,
                True,
                "right" if right else "left",
            )
        widgets.draw_divider(
            ui,
            table_x,
            table_y + theme.scaled(18, scale),
            table_w,
            scale,
            theme.PANEL_LIGHT,
            0.85,
        )
        row_y = table_y + theme.scaled(28, scale)
        row_h = theme.scaled(28, scale)
        idx = 0
        for mode_key in TRAINING_MODES:
            records = {
                rec.difficulty_key: rec
                for rec in self.records.records_for_mode(mode_key)
            }
            for diff_key in DIFFICULTY_PRESETS:
                rec = records.get(diff_key)
                if idx % 2 == 0:
                    ui.draw_rect(
                        table_x,
                        row_y - theme.scaled(4, scale),
                        table_w,
                        row_h - theme.scaled(2, scale),
                        theme.PANEL_LIGHT,
                        0.18,
                    )
                if rec and rec.plays > 0:
                    ui.draw_rect(
                        table_x,
                        row_y - theme.scaled(4, scale),
                        max(1.0, theme.scaled(2, scale)),
                        row_h - theme.scaled(2, scale),
                        theme.CYAN,
                        0.55,
                    )
                mode_lbl = (
                    (
                        rec.label
                        if rec and rec.label
                        else TRAINING_MODE_LABELS.get(mode_key, mode_key.upper())
                    )
                    if diff_key == DIFFICULTY_PRESETS[0]
                    else ""
                )
                values = (
                    mode_lbl,
                    DIFFICULTY_LABELS.get(diff_key, diff_key.upper()),
                    f"{rec.plays}" if rec and rec.plays > 0 else "—",
                    f"{rec.best_points} PTS" if rec and rec.best_points > 0 else "—",
                    f"{rec.best_accuracy:.1f}%"
                    if rec and rec.best_accuracy > 0
                    else "—",
                    f"×{rec.best_combo}" if rec and rec.best_combo > 0 else "—",
                    f"{rec.best_reaction * 1000.0:.0f} MS"
                    if rec and rec.best_reaction > 0
                    else "—",
                )
                for val, (_, start, span) in zip(values, cols):
                    right = start >= 0.45
                    tx = table_x + table_w * (start + span if right else start)
                    color = (
                        theme.CYAN
                        if start == 0.0 and val
                        else theme.MAGENTA
                        if start == 0.45 and val != "—"
                        else theme.TEXT
                    )
                    ui.draw_text(
                        str(val),
                        tx,
                        row_y,
                        theme.font("caption", scale),
                        color,
                        1.0,
                        right,
                        "right" if right else "left",
                    )
                row_y += row_h
                idx += 1
        ui.draw_text(
            "UNA PARTIDA SE REGISTRA UNA SOLA VEZ; LA ACTUALIZACIÓN DEL RÉCORD ES TRANSACCIONAL.",
            table_x,
            row_y + theme.scaled(14, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.9,
        )

    def _tab_rects(self, width: int, height: int) -> list[pygame.Rect]:
        scale, x, y, _, _ = _panel_bounds(width, height)
        start_x = x + theme.scaled(42, scale)
        tab_w = theme.scaled(330, scale)
        tab_h = theme.scaled(30, scale)
        gap = theme.scaled(18, scale)
        tab_y = int(y + theme.scaled(124, scale))
        return [
            pygame.Rect(int(start_x + i * (tab_w + gap)), tab_y, int(tab_w), int(tab_h))
            for i in range(len(self.PAGES))
        ]

    def _action_rects(self, width: int, height: int) -> list[pygame.Rect]:
        scale, x, y, panel_w, panel_h = _panel_bounds(width, height)
        total_w = theme.scaled(640, scale)
        gap = theme.scaled(16, scale)
        btn_w = (total_w - gap) / 2
        btn_h = theme.scaled(50, scale)
        action_y = int(y + panel_h - theme.scaled(104, scale))
        start_x = x + (panel_w - total_w) / 2
        return [
            pygame.Rect(
                int(start_x + i * (btn_w + gap)), action_y, int(btn_w), int(btn_h)
            )
            for i in range(len(self.ACTIONS))
        ]


def _format_duration(seconds: float) -> str:
    h, rem = divmod(max(0, int(round(float(seconds)))), 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h} H {m:02d} MIN"
    if m > 0:
        return f"{m} MIN {s:02d} S"
    return f"{s} S"


def _format_date(value: str) -> str:
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo:
            dt = dt.astimezone()
        return dt.strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return "—"
