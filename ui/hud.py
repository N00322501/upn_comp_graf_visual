from __future__ import annotations

import numpy as np

from camera import math3d
from config.defaults import Settings
from graphics.ui_renderer import UIRenderer
from ui import theme, widgets
from ui.animation import AnimatedValue
from ui.theme import format_clock, format_points


def _mix(
    first: tuple[int, ...], second: tuple[int, ...], amount: float
) -> tuple[int, ...]:
    amt = max(0.0, min(1.0, amount))
    return tuple((round(a + (b - a) * amt) for a, b in zip(first, second)))


class Hud:
    def __init__(self) -> None:
        self._score = AnimatedValue(0.0, 16.0)
        self._accuracy = AnimatedValue(0.0, 13.0)
        self._combo = AnimatedValue(0.0, 16.0)
        self._reveal = AnimatedValue(0.0, 9.0)
        self._session_ref = None

    def _sync_session(self, session) -> None:
        if session is self._session_ref:
            return
        self._session_ref = session
        stats = getattr(session, "stats", None)
        self._score.snap(float(getattr(stats, "points", 0)))
        self._accuracy.snap(float(getattr(stats, "accuracy", 0.0)))
        self._combo.snap(float(getattr(stats, "combo", 0)))
        self._reveal.snap(0.0)

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        settings: Settings,
        fps: float,
        info,
        feedback=None,
        active_targets: int = 0,
        session=None,
        mode_report=None,
        dt: float = 0.0,
        seconds: float = 0.0,
        objective_hud=None,
        camera=None,
        popups=None,
    ) -> None:
        scale = theme.ui_scale(width, height)
        self._sync_session(session)
        stats = getattr(session, "stats", None)
        self._score.set_target(float(getattr(stats, "points", 0)))
        self._accuracy.set_target(float(getattr(stats, "accuracy", 0.0)))
        self._combo.set_target(float(getattr(stats, "combo", 0)))
        score = self._score.update(dt)
        accuracy = self._accuracy.update(dt)
        combo = self._combo.update(dt)
        self._reveal.update(dt)
        reveal = 0.62 + 0.38 * theme.clamp01(self._reveal.value)
        if camera is not None and popups:
            self._draw_popups(ui, width, height, scale, camera, popups)
        self._draw_crosshair(ui, width, height, settings, scale, feedback)
        self._draw_status(
            ui, scale, session, mode_report, score, accuracy, combo, reveal
        )
        self._draw_objective(ui, scale, objective_hud, reveal, seconds)
        self._draw_timer(ui, width, scale, session, seconds)
        if settings.ui.show_fps:
            self._draw_fps(ui, width, height, scale, fps, info)
        self._draw_telemetry(ui, width, height, scale, stats, active_targets, reveal)
        self._draw_mode(ui, height, scale, mode_report)
        self._draw_combat(ui, width, height, scale, feedback, combo, seconds)
        weapon = bool(getattr(mode_report, "weapon_enabled", True))
        inst = (
            "A / D MOVERSE   ·   CLIC IZQ. DISPARAR   ·   ESC PAUSA   ·   F1 AYUDA   ·   F9 VSYNC   ·   F10 RESOLUCIÓN   ·   F11 PANTALLA COMPLETA"
            if weapon
            else "A / D MOVERSE   ·   MANTÉN LA RETÍCULA SOBRE EL OBJETIVO   ·   ESC PAUSA   ·   F1 AYUDA   ·   F9 VSYNC   ·   F10 RESOLUCIÓN   ·   F11 PANTALLA COMPLETA"
        )
        widgets.shadow_text(
            ui,
            inst,
            width / 2,
            height - theme.scaled(30, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.88,
            align="center",
        )

    def _draw_status(
        self,
        ui: UIRenderer,
        scale: float,
        session,
        report,
        score: float,
        accuracy: float,
        combo: float,
        reveal: float,
    ) -> None:
        x, y = (theme.scaled(34, scale), theme.scaled(26, scale))
        pw, ph = (theme.scaled(340, scale), theme.scaled(116, scale))
        accent = theme.CYAN
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=accent,
            fill_alpha=0.58 * reveal,
            border_alpha=0.3,
            top_bar=True,
            brackets=False,
        )
        mode_lbl = (
            getattr(report, "label", "PARTIDA LIBRE") if report else "PARTIDA LIBRE"
        )
        ui.draw_text(
            f"SALA 07 // {mode_lbl}",
            x + theme.scaled(16, scale),
            y + theme.scaled(11, scale),
            theme.font("micro", scale),
            accent,
            0.95,
            True,
        )
        widgets.shadow_text(
            ui,
            format_points(int(round(score))),
            x + theme.scaled(16, scale),
            y + theme.scaled(28, scale),
            theme.font("title", scale),
            accent,
            1.0,
            True,
        )
        ui.draw_text(
            "PUNTOS",
            x + theme.scaled(18, scale),
            y + theme.scaled(92, scale),
            theme.font("micro", scale),
            theme.MUTED,
            0.95,
        )
        right = x + pw - theme.scaled(16, scale)
        ui.draw_text(
            f"{accuracy:5.1f}%",
            right,
            y + theme.scaled(24, scale),
            theme.font("subtitle", scale),
            theme.MAGENTA,
            1.0,
            True,
            "right",
        )
        ui.draw_text(
            "PRECISIÓN",
            right,
            y + theme.scaled(52, scale),
            theme.font("micro", scale),
            theme.MUTED,
            0.95,
            align="right",
        )
        ui.draw_text(
            f"COMBO ×{int(round(combo))}",
            right,
            y + theme.scaled(72, scale),
            theme.font("caption", scale),
            theme.MAGENTA if combo >= 3.0 else theme.MUTED,
            1.0,
            True,
            "right",
        )

    def _draw_objective(
        self,
        ui: UIRenderer,
        scale: float,
        objective_hud,
        reveal: float,
        seconds: float,
    ) -> None:
        if objective_hud is None or not bool(getattr(objective_hud, "enabled", False)):
            return
        x, y = (theme.scaled(34, scale), theme.scaled(152, scale))
        pw, ph = (theme.scaled(340, scale), theme.scaled(82, scale))
        active = bool(getattr(objective_hud, "buff_active", False))
        accent = theme.GOLD if active else theme.CYAN
        border_alp = (
            widgets.pulse(seconds, 5.5, 0.38, 0.82) if active else 0.3
        )
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=accent,
            fill_alpha=0.58 * reveal,
            border_alpha=border_alp,
            top_bar=True,
            brackets=active,
        )
        lbl = str(getattr(objective_hud, "label", "OBJETIVO"))
        comp = int(getattr(objective_hud, "completions", 0))
        ui.draw_text(
            f"OPCIONAL // {lbl}",
            x + theme.scaled(14, scale),
            y + theme.scaled(10, scale),
            theme.font("micro", scale),
            theme.GOLD,
            0.96,
            True,
        )
        if comp > 0:
            ui.draw_text(
                f"×{comp}",
                x + pw - theme.scaled(14, scale),
                y + theme.scaled(10, scale),
                theme.font("micro", scale),
                theme.GOLD,
                0.96,
                True,
                "right",
            )
        status = str(getattr(objective_hud, "status_text", ""))
        st_sz = theme.fit_size(
            ui, status, "caption", scale, pw - theme.scaled(28, scale), True
        )
        ui.draw_text(
            status,
            x + theme.scaled(14, scale),
            y + theme.scaled(34, scale),
            st_sz,
            theme.GOLD if active else theme.TEXT,
            1.0,
            True,
        )
        prog = max(0.0, min(1.0, float(getattr(objective_hud, "progress", 0.0))))
        widgets.draw_progress_bar(
            ui,
            x + theme.scaled(14, scale),
            y + ph - theme.scaled(15, scale),
            pw - theme.scaled(28, scale),
            theme.scaled(5, scale),
            prog,
            scale,
            theme.GOLD if active else theme.CYAN,
            0.95,
            0.28,
        )

    def _draw_popups(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        scale: float,
        camera,
        popups,
    ) -> None:
        vp = camera.view_projection(width, height)
        cam_pos = np.asarray(camera.position, dtype=np.float32)
        for popup in popups:
            if not popup.alive:
                continue
            alpha = float(popup.alpha)
            if alpha <= 0.02:
                continue
            projected = math3d.project_point(popup.position, vp, width, height)
            if projected is None:
                continue
            sx, sy = projected
            dist = float(np.linalg.norm(popup.position - cam_pos))
            dist_scale = max(0.74, min(1.28, 10.5 / max(4.0, dist)))
            main_sz = max(
                11,
                int(round(theme.scaled(21, scale) * popup.pop_scale * dist_scale)),
            )
            widgets.shadow_text(
                ui,
                popup.text,
                sx,
                sy,
                main_sz,
                popup.color,
                alpha,
                True,
                "center",
            )
            if popup.subtext:
                sub_sz = max(
                    9,
                    int(round(theme.scaled(12, scale) * popup.pop_scale * dist_scale)),
                )
                widgets.shadow_text(
                    ui,
                    popup.subtext,
                    sx,
                    sy - main_sz * 0.72,
                    sub_sz,
                    theme.WHITE if popup.subtext == "CENTRO" else popup.color,
                    alpha * 0.95,
                    True,
                    "center",
                )

    def _draw_timer(
        self,
        ui: UIRenderer,
        width: int,
        scale: float,
        session,
        seconds: float = 0.0,
    ) -> None:
        rem = float(getattr(session, "remaining", 0.0))
        dur = max(0.001, float(getattr(session, "duration", 1.0) or 1.0))
        max_errors = getattr(session, "max_errors", None)
        stats = getattr(session, "stats", None)
        errors = int(getattr(stats, "errors", 0))
        at_error_limit = max_errors is not None and errors >= int(max_errors)
        urgent = rem <= 10.0 or at_error_limit
        accent = theme.DANGER if urgent else theme.CYAN
        has_err_rule = max_errors is not None
        pw = theme.scaled(296 if has_err_rule else 256, scale)
        ph = theme.scaled(134 if has_err_rule else 116, scale)
        x, y = ((width - pw) / 2, theme.scaled(20, scale))
        border_alp = (
            widgets.pulse(seconds, 5.0, 0.34, 0.72) if at_error_limit else 0.34
        )
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=accent,
            fill_alpha=0.58,
            border_alpha=border_alp,
            brackets=False,
        )
        widgets.shadow_text(
            ui,
            format_clock(rem),
            width / 2,
            y + theme.scaled(12 if has_err_rule else 14, scale),
            theme.font("title", scale),
            theme.TEXT if not rem <= 10.0 else theme.DANGER,
            1.0,
            True,
            "center",
        )
        ui.draw_text(
            "TIEMPO RESTANTE",
            x + theme.scaled(16, scale),
            y + theme.scaled(68 if has_err_rule else 72, scale),
            theme.font("micro", scale),
            theme.MUTED,
            0.95,
        )
        ui.draw_text(
            str(getattr(session, "difficulty", "—")),
            x + pw - theme.scaled(16, scale),
            y + theme.scaled(68 if has_err_rule else 72, scale),
            theme.font("micro", scale),
            accent,
            0.95,
            True,
            "right",
        )
        bar_y = y + (theme.scaled(90, scale) if has_err_rule else ph - theme.scaled(14, scale))
        widgets.draw_progress_bar(
            ui,
            x + theme.scaled(16, scale),
            bar_y,
            pw - theme.scaled(32, scale),
            theme.scaled(4, scale),
            rem / dur,
            scale,
            theme.DANGER if rem <= 10.0 else theme.CYAN,
            0.9,
            0.28,
        )
        if has_err_rule:
            err_col = (
                theme.DANGER
                if at_error_limit
                else theme.MAGENTA
                if int(max_errors) > 0 and errors >= max(1, int(max_errors) - 1)
                else theme.TEXT
            )
            err_txt = (
                f"¡AL LÍMITE! {errors} / {max_errors}"
                if at_error_limit
                else f"{errors} / {max_errors}"
            )
            ui.draw_text(
                "MÁX. ERRORES",
                x + theme.scaled(16, scale),
                y + theme.scaled(104, scale),
                theme.font("micro", scale),
                theme.MUTED,
                0.95,
            )
            ui.draw_text(
                err_txt,
                x + pw - theme.scaled(16, scale),
                y + theme.scaled(102, scale),
                theme.font("caption", scale),
                err_col,
                1.0,
                True,
                "right",
            )

    def _draw_fps(
        self, ui: UIRenderer, width: int, height: int, scale: float, fps: float, info
    ) -> None:
        pw, ph = (theme.scaled(212, scale), theme.scaled(62, scale))
        x = width - pw - theme.scaled(34, scale)
        y = theme.scaled(26, scale)
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=theme.BLUE,
            fill_alpha=0.5,
            border_alpha=0.26,
            brackets=False,
        )
        widgets.shadow_text(
            ui,
            f"{fps:5.1f} FPS",
            x + theme.scaled(14, scale),
            y + theme.scaled(9, scale),
            theme.font("subtitle", scale),
            theme.TEXT,
            1.0,
            True,
        )
        ui.draw_text(
            f"{width}×{height}  ·  VSYNC {('ON' if info and info.vsync else 'OFF')}",
            x + theme.scaled(14, scale),
            y + theme.scaled(40, scale),
            theme.font("micro", scale),
            theme.MUTED,
            0.92,
        )

    def _draw_telemetry(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        scale: float,
        stats,
        active_targets: int,
        reveal: float,
    ) -> None:
        pw, ph = (theme.scaled(352, scale), theme.scaled(94, scale))
        x = width - pw - theme.scaled(34, scale)
        y = height - theme.scaled(54, scale) - ph
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=theme.BLUE,
            fill_alpha=0.54 * reveal,
            border_alpha=0.26,
            brackets=False,
        )
        ui.draw_text(
            "SESIÓN // TELEMETRÍA",
            x + theme.scaled(14, scale),
            y + theme.scaled(10, scale),
            theme.font("micro", scale),
            theme.BLUE,
            0.95,
            True,
        )
        shots = int(getattr(stats, "shots", 0))
        hits = int(getattr(stats, "hits", 0))
        misses = int(getattr(stats, "misses", 0))
        destroyed = int(getattr(stats, "destroyed", 0))
        escaped = int(getattr(stats, "escaped", 0))
        max_combo = int(getattr(stats, "max_combo", 0))
        rows = (
            f"DISPAROS {shots:03d}   ·   ACIERTOS {hits:03d}   ·   FALLOS {misses:03d}",
            f"DESTRUIDOS {destroyed:03d}   ·   EN SALA {active_targets:02d}   ·   ESCAPADOS {escaped:03d}",
            f"COMBO MÁXIMO ×{max_combo}",
        )
        row_y = y + theme.scaled(30, scale)
        for idx, text in enumerate(rows):
            ui.draw_text(
                text,
                x + theme.scaled(14, scale),
                row_y,
                theme.font("caption", scale),
                theme.TEXT if idx < 2 else theme.MAGENTA,
                0.96,
            )
            row_y += theme.scaled(19, scale)

    def _draw_mode(self, ui: UIRenderer, height: int, scale: float, report) -> None:
        if not report:
            return
        metrics = tuple(getattr(report, "metrics", ()) or ())
        pw = theme.scaled(360, scale)
        ph = theme.scaled(38, scale) + len(metrics) * theme.scaled(22, scale)
        x = theme.scaled(34, scale)
        y = max(theme.scaled(190, scale), height - theme.scaled(54, scale) - ph)
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=theme.CYAN,
            fill_alpha=0.52,
            border_alpha=0.24,
            brackets=False,
        )
        ui.draw_text(
            f"MODO // {report.label}",
            x + theme.scaled(14, scale),
            y + theme.scaled(10, scale),
            theme.font("micro", scale),
            theme.CYAN,
            0.95,
            True,
        )
        row_y = y + theme.scaled(32, scale)
        for lbl, val in metrics:
            ui.draw_text(
                lbl,
                x + theme.scaled(14, scale),
                row_y,
                theme.font("micro", scale),
                theme.MUTED,
                0.92,
            )
            ui.draw_text(
                val,
                x + pw - theme.scaled(14, scale),
                row_y,
                theme.font("caption", scale),
                theme.TEXT,
                0.95,
                True,
                "right",
            )
            row_y += theme.scaled(22, scale)

    def _draw_combat(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        scale: float,
        feedback,
        combo: float,
        seconds: float,
    ) -> None:
        kill = float(getattr(feedback, "kill", 0.0))
        hit = float(getattr(feedback, "hit", 0.0))
        miss = float(getattr(feedback, "miss", 0.0))
        if kill > 0.02:
            txt, col, alp = ("OBJETIVO DESTRUIDO", theme.MAGENTA, min(1.0, kill * 1.5))
        elif hit > 0.02:
            txt, col, alp = ("IMPACTO", theme.CYAN, min(1.0, hit * 1.5))
        elif miss > 0.02:
            txt, col, alp = ("FALLO", theme.DANGER, min(1.0, miss * 1.5))
        else:
            txt = ""
        if txt:
            widgets.shadow_text(
                ui,
                txt,
                width / 2,
                height / 2 + theme.scaled(56, scale),
                theme.font("caption", scale),
                col,
                alp,
                True,
                "center",
            )
        if combo >= 3.0:
            glow = widgets.pulse(seconds, 5.0, 0.7, 1.0)
            widgets.shadow_text(
                ui,
                f"COMBO ×{int(round(combo))}",
                width / 2,
                height / 2 - theme.scaled(96, scale),
                theme.font("heading", scale),
                theme.MAGENTA,
                glow,
                True,
                "center",
            )

    def _draw_crosshair(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        settings: Settings,
        scale: float,
        feedback=None,
    ) -> None:
        cross = settings.crosshair
        f = max(0.75, min(2.0, height / theme.BASE_HEIGHT))
        kick = max(0.0, min(1.0, float(getattr(feedback, "kick", 0.0))))
        hit = max(0.0, min(1.0, float(getattr(feedback, "hit", 0.0))))
        kill = max(0.0, min(1.0, float(getattr(feedback, "kill", 0.0))))
        miss = max(0.0, min(1.0, float(getattr(feedback, "miss", 0.0))))
        gap = max(1, int(round(cross.gap * f))) + int(round(kick * 10.0 * f))
        length = max(2, int(round(cross.length * f)))
        thick = max(1, int(round(cross.thickness * f)))
        dot = max(0, int(round(cross.dot * f)))
        col = theme.hex_to_rgb(cross.color)
        if miss > 0.0:
            col = _mix(col, theme.DANGER, min(1.0, miss * 1.2))
        if hit > 0.0 or kill > 0.0:
            col = _mix(col, theme.WHITE, min(1.0, max(hit, kill) * 0.9))
        cx, cy = (width // 2, height // 2)
        arms = (
            (cx - gap - length, cy - thick // 2, length, thick),
            (cx + gap, cy - thick // 2, length, thick),
            (cx - thick // 2, cy - gap - length, thick, length),
            (cx - thick // 2, cy + gap, thick, length),
        )
        for ax, ay, aw, ah in arms:
            ui.draw_rect(ax - 1, ay - 1, aw + 2, ah + 2, (0, 0, 0), 0.55)
            ui.draw_rect(ax, ay, aw, ah, col, 0.95)
        if dot:
            ui.draw_rect(
                cx - dot // 2 - 1, cy - dot // 2 - 1, dot + 2, dot + 2, (0, 0, 0), 0.55
            )
            ui.draw_rect(cx - dot // 2, cy - dot // 2, dot, dot, col, 1.0)
        tick = max(1, int(round(2.0 * f)))
        outer = gap + length + int(round(8.0 * f))
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            ui.draw_rect(
                cx + sx * outer, cy + sy * outer - tick / 2, tick, tick, col, 0.42
            )
        marker = max(hit, kill)
        if marker > 0.02:
            dest = kill > 0.02
            m_alpha = min(1.0, marker * 1.6)
            m_t = max(2.0, (3.0 if dest else 2.0) * f)
            inner = gap + length + int(round(3.0 * f))
            outer_m = inner + int(round((9.0 if dest else 6.0) * f))
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                ui.draw_line(
                    cx + sx * inner,
                    cy + sy * inner,
                    cx + sx * outer_m,
                    cy + sy * outer_m,
                    theme.WHITE,
                    m_t,
                    m_alpha,
                )
            if dest:
                box = outer_m + int(round(5.0 * f))
                tsz = max(2, int(round(4.0 * f)))
                for bx, by in (
                    (-box, -box),
                    (box - tsz, -box),
                    (-box, box - tsz),
                    (box - tsz, box - tsz),
                ):
                    ui.draw_rect(cx + bx, cy + by, tsz, tsz, theme.MAGENTA, m_alpha)

    def render_help(
        self, ui: UIRenderer, width: int, height: int, info, mode_report=None
    ) -> None:
        scale = theme.ui_scale(width, height)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.68)
        pw, ph = (theme.scaled(820, scale), theme.scaled(646, scale))
        x, y = ((width - pw) / 2, (height - ph) / 2)
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=theme.CYAN,
            fill_alpha=0.95,
            border_alpha=0.36,
        )
        widgets.draw_badge(
            ui,
            x + theme.scaled(42, scale),
            y + theme.scaled(24, scale),
            "AYUDA // CONTROLES",
            scale,
            theme.CYAN,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "CONTROLES",
            x + theme.scaled(42, scale),
            y + theme.scaled(50, scale),
            theme.font("title", scale),
            theme.TEXT,
            1.0,
            True,
        )
        ui.draw_text(
            f"SALA TÉCNICA · {getattr(mode_report, 'label', 'PARTIDA')}",
            x + theme.scaled(44, scale),
            y + theme.scaled(104, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
        )
        widgets.draw_divider(
            ui,
            x + theme.scaled(42, scale),
            y + theme.scaled(128, scale),
            pw - theme.scaled(84, scale),
            scale,
            theme.CYAN,
            0.3,
        )
        weapon = bool(getattr(mode_report, "weapon_enabled", True))
        rows = (
            ("MOUSE", "MIRAR ALREDEDOR"),
            ("A / D  ·  ← / →", "MOVERSE DE IZQUIERDA A DERECHA"),
            (
                "CLIC IZQUIERDO",
                "DISPARAR · MANTENER PARA AUTOMÁTICO"
                if weapon
                else "NO SE DISPARA: MANTÉN LA RETÍCULA SOBRE EL OBJETIVO",
            ),
            ("ESC", "PAUSA LA PARTIDA Y LIBERA EL CURSOR"),
            ("F1", "MOSTRAR / OCULTAR ESTA AYUDA"),
            ("F3", "MOSTRAR / OCULTAR FPS"),
            ("F9", "CONMUTAR VSYNC"),
            ("F10", "CAMBIAR RESOLUCIÓN DE VENTANA"),
            ("F11", "PANTALLA COMPLETA"),
        )
        row_y = y + theme.scaled(144, scale)
        for key, act in rows:
            ui.draw_text(
                key,
                x + theme.scaled(44, scale),
                row_y,
                theme.font("body", scale),
                theme.CYAN,
                0.95,
                True,
            )
            ui.draw_text(
                act,
                x + theme.scaled(260, scale),
                row_y,
                theme.font("body", scale),
                theme.TEXT,
                0.92,
            )
            widgets.draw_divider(
                ui,
                x + theme.scaled(42, scale),
                row_y + theme.scaled(30, scale),
                pw - theme.scaled(84, scale),
                scale,
                theme.PANEL_LIGHT,
                0.55,
            )
            row_y += theme.scaled(46, scale)
        engine = info.version if info else "—"
        ui.draw_text(
            f"OPENGL {engine}   ·   MSAA {(info.samples if info else 0)}×   ·   VSYNC {('ON' if info and info.vsync else 'OFF')}",
            x + pw / 2,
            y + ph - theme.scaled(34, scale),
            theme.font("caption", scale),
            theme.DIM,
            0.95,
            align="center",
        )

    def render_toast(
        self, ui: UIRenderer, width: int, height: int, text: str, alpha: float = 1.0
    ) -> None:
        if not text or alpha <= 0:
            return
        scale = theme.ui_scale(width, height)
        sz = theme.font("caption", scale)
        tw, th = ui.measure_text(text, sz, True)
        pw, ph = (tw + theme.scaled(58, scale), th + theme.scaled(22, scale))
        x = (width - pw) / 2
        y = theme.scaled(164, scale)
        widgets.draw_panel(
            ui,
            x,
            y,
            pw,
            ph,
            scale,
            accent=theme.CYAN,
            fill_alpha=0.92 * alpha,
            border_alpha=0.38 * alpha,
            brackets=False,
        )
        ui.draw_text(
            text,
            width / 2,
            y + theme.scaled(11, scale),
            sz,
            theme.CYAN,
            alpha,
            True,
            align="center",
        )
