from __future__ import annotations

import pygame
from gameplay.difficulty import difficulty_label, profile_for

from config.defaults import (
    CROSSHAIR_PRESETS,
    DIFFICULTY_LABELS,
    DIFFICULTY_PRESETS,
    DURATION_MODES,
    FOV_MAX,
    FOV_MIN,
    RESOLUTION_PRESETS,
    SENSITIVITY_MAX,
    SENSITIVITY_MIN,
    TRAINING_MODE_LABELS,
    TRAINING_MODES,
    Settings,
)
from graphics.ui_renderer import UIRenderer
from ui import theme, widgets
from ui.animation import AnimatedValue
from ui.widgets import Button


def _effective_duration(settings: Settings) -> int:
    if settings.modes.selected == "speed":
        return int(settings.modes.speed.duration)
    return int(settings.match.duration_seconds)


class MainMenu:
    OPTIONS = (
        (
            "play",
            "JUGAR",
            "Inicia el modo seleccionado con la duración, dificultad y puntuación actuales.",
        ),
        (
            "training",
            "ENTRENAMIENTO",
            "Elige entre Precisión, Reflejos, Velocidad y Seguimiento antes de jugar.",
        ),
        (
            "stats",
            "ESTADÍSTICAS",
            "Consulta récords personales, partidas jugadas y mejores marcas por modo.",
        ),
        (
            "settings",
            "CONFIGURACIÓN",
            "Sensibilidad, ventana, audio, duración, dificultad y retícula.",
        ),
        (
            "exit",
            "SALIR",
            "Cierra la aplicación liberando todos los recursos gráficos.",
        ),
    )

    def __init__(self) -> None:
        self.selected = 0
        self.buttons = [
            Button(action, label, description)
            for action, label, description in self.OPTIONS
        ]
        self._hover = [AnimatedValue(0.0, 18.0) for _ in self.OPTIONS]
        self._reveal = AnimatedValue(0.0, 7.0)

    def _item_rects(self, width: int, height: int) -> list[pygame.Rect]:
        scale = theme.ui_scale(width, height)
        x = theme.scaled(132, scale)
        y = theme.scaled(430, scale)
        item_w = theme.scaled(560, scale)
        item_h = theme.scaled(62, scale)
        gap = theme.scaled(12, scale)
        return [
            pygame.Rect(x, y + index * (item_h + gap), item_w, item_h)
            for index in range(len(self.OPTIONS))
        ]

    def update(self, inp, width: int, height: int) -> str | None:
        if inp.was_pressed(pygame.K_UP) or inp.was_pressed(pygame.K_w):
            self.selected = (self.selected - 1) % len(self.OPTIONS)
        if inp.was_pressed(pygame.K_DOWN) or inp.was_pressed(pygame.K_s):
            self.selected = (self.selected + 1) % len(self.OPTIONS)
        rects = self._item_rects(width, height)
        for index, (button, rect) in enumerate(zip(self.buttons, rects)):
            button.poll(inp, rect)
            if button.hovered:
                self.selected = index
            if button.activated(inp, rect):
                return button.key
        if inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER):
            return self.OPTIONS[self.selected][0]
        if inp.was_pressed(pygame.K_ESCAPE):
            return "exit"
        return None

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        settings: Settings,
        info,
        fps: float,
        records=None,
        seconds: float = 0.0,
        dt: float = 0.0,
    ) -> None:
        scale = theme.ui_scale(width, height)
        mode = (
            settings.modes.selected
            if settings.modes.selected in TRAINING_MODES
            else "precision"
        )
        accent = theme.MODE_ACCENTS.get(mode, theme.CYAN)
        self._reveal.update(dt)
        reveal = theme.ease_out_cubic(self._reveal.value)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.58)
        widgets.draw_animated_backdrop(ui, width, height, seconds, accent, 0.9)
        widgets.draw_vignette(ui, width, height, 0.2)
        ui.draw_rect(0, 0, width * 0.54, height, theme.BG, 0.3)
        ui.draw_rect(0, 0, theme.scaled(4, scale), height, accent, 0.78)
        ui.draw_rect(
            0,
            0,
            theme.scaled(2, scale),
            height,
            theme.MAGENTA,
            widgets.pulse(seconds, 1.4, 0.18, 0.48),
        )
        margin = theme.scaled(132, scale)
        widgets.draw_hero_reticle(
            ui,
            theme.scaled(764, scale),
            theme.scaled(252, scale),
            theme.scaled(112, scale),
            seconds,
            accent,
            0.18 + 0.28 * reveal,
        )
        widgets.draw_badge(
            ui,
            margin,
            theme.scaled(62, scale),
            "SIMULACIÓN // GALERÍA 07",
            scale,
            accent,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "GALERÍA",
            margin,
            theme.scaled(112, scale),
            theme.scaled(92, scale),
            theme.TEXT,
            1.0,
            True,
        )
        widgets.shadow_text(
            ui,
            "DE TIRO 3D",
            margin,
            theme.scaled(212, scale),
            theme.scaled(92, scale),
            accent,
            1.0,
            True,
        )
        ui.draw_rect(
            margin,
            theme.scaled(330, scale),
            theme.scaled(240, scale),
            theme.scaled(3, scale),
            theme.MAGENTA,
            0.85,
        )
        widgets.shadow_text(
            ui,
            "ENTRENADOR DE PUNTERÍA · OPENGL 3.3 CORE",
            margin,
            theme.scaled(352, scale),
            theme.font("body", scale),
            theme.MUTED,
            0.95,
        )
        rects = self._item_rects(width, height)
        for index, (button, rect) in enumerate(zip(self.buttons, rects)):
            selected = index == self.selected
            state = button.state
            if state == widgets.NORMAL and selected:
                state = widgets.HOVER
            active = state in (widgets.HOVER, widgets.PRESSED)
            self._hover[index].set_target(1.0 if active else 0.0)
            hover = self._hover[index].update(dt)
            if button.key == "exit":
                variant = widgets.DANGER
                button_accent = theme.MAGENTA
            elif button.key == "play":
                variant = widgets.PRIMARY
                button_accent = accent
            else:
                variant = widgets.SECONDARY
                button_accent = accent
            if active:
                widgets.draw_focus_glow(ui, rect, button_accent, hover, scale)
            widgets.draw_button(
                ui,
                rect,
                f"0{index + 1}   {button.label}",
                state,
                scale,
                accent=button_accent,
                variant=variant,
                hover=hover,
                label_size=theme.font("subtitle", scale),
            )
        description = self.OPTIONS[self.selected][2]
        widgets.draw_badge(
            ui, margin, theme.scaled(808, scale), "INFO", scale, theme.CYAN, alpha=0.9
        )
        widgets.shadow_text(
            ui,
            description,
            margin + theme.scaled(74, scale),
            theme.scaled(812, scale),
            theme.font("body", scale),
            theme.MUTED,
            0.92,
        )
        widgets.shadow_text(
            ui,
            "FLECHAS NAVEGAR   ·   ENTER / CLIC SELECCIONAR   ·   ESC SALIR",
            margin,
            height - theme.scaled(52, scale),
            theme.font("label", scale),
            theme.DIM,
            0.95,
        )
        self._render_telemetry(
            ui, width, height, scale, settings, info, fps, records, accent
        )

    def _render_telemetry(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        scale: float,
        settings: Settings,
        info,
        fps: float,
        records,
        accent=theme.CYAN,
    ) -> None:
        panel_w = theme.scaled(430, scale)
        panel_h = theme.scaled(560, scale)
        x = width - panel_w - theme.scaled(128, scale)
        y = theme.scaled(190, scale)
        widgets.draw_panel(
            ui,
            x,
            y,
            panel_w,
            panel_h,
            scale,
            accent=accent,
            fill_alpha=0.84,
            border_alpha=0.34,
        )
        widgets.draw_section_header(
            ui,
            x + theme.scaled(24, scale),
            y + theme.scaled(20, scale),
            panel_w - theme.scaled(48, scale),
            "TELEMETRÍA // SALA 07",
            scale,
            accent,
            subtitle="SISTEMA OPERATIVO",
            right_text=f"{fps:5.1f} FPS",
        )
        mode = (
            settings.modes.selected
            if settings.modes.selected in TRAINING_MODES
            else "precision"
        )
        record_value = "—"
        if records is not None:
            best = int(records.best_points(mode, settings.difficulty.preset))
            record_value = f"{best} PTS" if best > 0 else "—"
        rows = (
            ("MODO ACTUAL", TRAINING_MODE_LABELS.get(mode, mode.upper())),
            ("DURACIÓN", f"{_effective_duration(settings)} s"),
            ("DIFICULTAD", difficulty_label(settings.difficulty)),
            ("RÉCORD PERSONAL", record_value),
            ("OPENGL", info.version if info else "—"),
            ("GPU", info.renderer if info else "—"),
            ("VSYNC", "ON" if settings.window.vsync else "OFF"),
            ("RESOLUCIÓN", f"{width}×{height}"),
        )
        row_y = y + theme.scaled(104, scale)
        for label, value in rows:
            display = str(value)
            if len(display) > 30:
                display = display[:29] + "…"
            row_y += widgets.draw_metric_row(
                ui,
                x + theme.scaled(24, scale),
                row_y,
                panel_w - theme.scaled(48, scale),
                scale,
                label,
                display,
                accent=theme.TEXT,
                label_size=theme.font("caption", scale),
                value_size=theme.font("body", scale),
            ) + theme.scaled(8, scale)
        footer_y = y + panel_h - theme.scaled(116, scale)
        widgets.draw_section_header(
            ui,
            x + theme.scaled(24, scale),
            footer_y,
            panel_w - theme.scaled(48, scale),
            "CONTROLES RÁPIDOS",
            scale,
            accent,
        )
        for index, text in enumerate(
            (
                "MOUSE  ·  MIRAR EN PARTIDA",
                "ESC  ·  PAUSA / LIBERAR CURSOR",
                "F1  ·  AYUDA DE CONTROLES",
            )
        ):
            ui.draw_text(
                text,
                x + theme.scaled(24, scale),
                footer_y + theme.scaled(28 + index * 22, scale),
                theme.font("caption", scale),
                theme.MUTED,
                0.9,
            )


class PauseMenu:
    OPTIONS = (
        (
            "resume",
            "REANUDAR",
            "Vuelve a la partida sin reiniciar el tiempo ni las estadísticas.",
        ),
        (
            "restart",
            "REINICIAR PARTIDA",
            "Descarta la partida actual y empieza una nueva cuenta atrás.",
        ),
        (
            "settings",
            "CONFIGURACIÓN",
            "Ajusta cámara, ventana, audio, duración, dificultad y retícula.",
        ),
        (
            "menu",
            "SALIR AL MENÚ",
            "Cancela la partida actual y vuelve al menú principal.",
        ),
        ("exit", "SALIR DEL JUEGO", "Cierra la aplicación."),
    )

    def __init__(self) -> None:
        self.selected = 0
        self.buttons = [
            Button(action, label, description)
            for action, label, description in self.OPTIONS
        ]
        self._hover = [AnimatedValue(0.0, 18.0) for _ in self.OPTIONS]

    def _item_rects(self, width: int, height: int) -> list[pygame.Rect]:
        scale = theme.ui_scale(width, height)
        panel_w = theme.scaled(660, scale)
        panel_h = theme.scaled(660, scale)
        x = (width - panel_w) / 2
        y = (height - panel_h) / 2
        item_x = x + theme.scaled(26, scale)
        item_y = y + theme.scaled(154, scale)
        item_w = panel_w - theme.scaled(52, scale)
        item_h = theme.scaled(58, scale)
        gap = theme.scaled(8, scale)
        return [
            pygame.Rect(item_x, item_y + index * (item_h + gap), item_w, item_h)
            for index in range(len(self.OPTIONS))
        ]

    def update(self, inp, width: int, height: int) -> str | None:
        if inp.was_pressed(pygame.K_UP) or inp.was_pressed(pygame.K_w):
            self.selected = (self.selected - 1) % len(self.OPTIONS)
        if inp.was_pressed(pygame.K_DOWN) or inp.was_pressed(pygame.K_s):
            self.selected = (self.selected + 1) % len(self.OPTIONS)
        rects = self._item_rects(width, height)
        for index, (button, rect) in enumerate(zip(self.buttons, rects)):
            button.poll(inp, rect)
            if button.hovered:
                self.selected = index
            if button.activated(inp, rect):
                return button.key
        if inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER):
            return self.OPTIONS[self.selected][0]
        if inp.was_pressed(pygame.K_ESCAPE):
            return "resume"
        return None

    def render(
        self,
        ui: UIRenderer,
        width: int,
        height: int,
        seconds: float = 0.0,
        session=None,
        mode_report=None,
        dt: float = 0.0,
    ) -> None:
        scale = theme.ui_scale(width, height)
        ui.draw_rect(0, 0, width, height, theme.BG, 0.7)
        widgets.draw_animated_backdrop(ui, width, height, seconds, theme.MAGENTA, 0.55)
        widgets.draw_vignette(ui, width, height, 0.22)
        panel_w = theme.scaled(660, scale)
        panel_h = theme.scaled(660, scale)
        x = (width - panel_w) / 2
        y = (height - panel_h) / 2
        widgets.draw_panel(
            ui,
            x,
            y,
            panel_w,
            panel_h,
            scale,
            accent=theme.MAGENTA,
            fill_alpha=0.95,
            border_alpha=0.38,
        )
        widgets.draw_badge(
            ui,
            x + theme.scaled(40, scale),
            y + theme.scaled(26, scale),
            "SISTEMA EN PAUSA",
            scale,
            theme.MAGENTA,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "PAUSA",
            x + theme.scaled(40, scale),
            y + theme.scaled(54, scale),
            theme.scaled(48, scale),
            theme.TEXT,
            1.0,
            True,
        )
        subtitle = "PARTIDA EN PAUSA · TIEMPO, OBJETIVOS Y MOVIMIENTO CONGELADOS"
        if mode_report is not None:
            subtitle = f"{getattr(mode_report, 'label', 'PARTIDA')} · {subtitle}"
        ui.draw_text(
            subtitle,
            x + theme.scaled(42, scale),
            y + theme.scaled(108, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
        )
        widgets.draw_divider(
            ui,
            x + theme.scaled(40, scale),
            y + theme.scaled(130, scale),
            panel_w - theme.scaled(80, scale),
            scale,
            theme.MAGENTA,
            0.35,
        )
        rects = self._item_rects(width, height)
        for index, (button, rect) in enumerate(zip(self.buttons, rects)):
            selected = index == self.selected
            state = button.state
            if state == widgets.NORMAL and selected:
                state = widgets.HOVER
            active = state in (widgets.HOVER, widgets.PRESSED)
            self._hover[index].set_target(1.0 if active else 0.0)
            hover = self._hover[index].update(dt)
            if button.key in ("exit", "menu"):
                variant = widgets.DANGER
                accent = theme.MAGENTA
            elif button.key == "resume":
                variant = widgets.PRIMARY
                accent = theme.CYAN
            else:
                variant = widgets.SECONDARY
                accent = theme.CYAN
            if active:
                widgets.draw_focus_glow(ui, rect, accent, hover, scale)
            widgets.draw_button(
                ui,
                rect,
                button.label,
                state,
                scale,
                accent=accent,
                variant=variant,
                hover=hover,
                label_size=theme.font("subtitle", scale),
            )
        widgets.shadow_text(
            ui,
            self.OPTIONS[self.selected][2],
            x + panel_w / 2,
            y + theme.scaled(514, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.92,
            align="center",
        )
        ui.draw_text(
            "ENTER CONFIRMAR   ·   FLECHAS NAVEGAR   ·   ESC REANUDAR",
            x + panel_w / 2,
            y + panel_h - theme.scaled(38, scale),
            theme.font("caption", scale),
            theme.DIM,
            0.95,
            align="center",
        )


class SettingsMenu:
    LEFT_ROWS = ("sensitivity", "fov", "invert", "resolution", "fullscreen", "vsync")
    RIGHT_ROWS = (
        "master_volume",
        "effects_volume",
        "music_volume",
        "music_enabled",
        "duration",
        "custom_duration",
        "difficulty",
        "crosshair",
        "fps",
    )
    ACTIONS = ("apply", "back")
    ALL_ROWS = (*LEFT_ROWS, *RIGHT_ROWS, *ACTIONS)
    LABELS = {
        "sensitivity": "SENSIBILIDAD DEL MOUSE",
        "fov": "CAMPO DE VISIÓN (FOV)",
        "invert": "INVERTIR EJE Y",
        "resolution": "RESOLUCIÓN DE VENTANA",
        "fullscreen": "PANTALLA COMPLETA",
        "vsync": "VSYNC",
        "master_volume": "VOLUMEN GENERAL",
        "effects_volume": "VOLUMEN DE EFECTOS",
        "music_volume": "VOLUMEN DE MÚSICA",
        "music_enabled": "MÚSICA AMBIENTAL",
        "duration": "DURACIÓN DE PARTIDA",
        "custom_duration": "DURACIÓN PERSONALIZADA",
        "difficulty": "DIFICULTAD",
        "crosshair": "COLOR DE RETÍCULA",
        "fps": "MOSTRAR FPS",
        "apply": "GUARDAR Y VOLVER",
        "back": "VOLVER",
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.selected = 0
        self.buttons = {
            "apply": Button("apply", "GUARDAR Y VOLVER"),
            "back": Button("back", "VOLVER"),
        }
        self._pressed_row: str | None = None
        self._mouse_position: tuple[int, int] = (0, 0)
        self._hover = {key: AnimatedValue(0.0, 20.0) for key in self.ALL_ROWS}

    def _current_resolution_index(self) -> int:
        current = (self.settings.window.width, self.settings.window.height)
        if current in RESOLUTION_PRESETS:
            return RESOLUTION_PRESETS.index(current)
        return min(
            range(len(RESOLUTION_PRESETS)),
            key=lambda i: (
                abs(RESOLUTION_PRESETS[i][0] - current[0])
                + abs(RESOLUTION_PRESETS[i][1] - current[1])
            ),
        )

    def _row_enabled(self, row: str) -> bool:
        if row == "custom_duration":
            return self.settings.match.duration_mode == "custom"
        return True

    def _navigable(self) -> list[str]:
        return [row for row in self.ALL_ROWS if self._row_enabled(row)]

    def update(self, inp, width: int, height: int) -> str | None:
        self._mouse_position = inp.mouse_position
        rows = self._navigable()
        if not rows:
            return None
        if (
            self.selected < 0
            or self.selected >= len(self.ALL_ROWS)
            or self.ALL_ROWS[self.selected] not in rows
        ):
            self.selected = self.ALL_ROWS.index(rows[0])
        index = rows.index(self.ALL_ROWS[self.selected])
        if inp.was_pressed(pygame.K_UP) or inp.was_pressed(pygame.K_w):
            index = (index - 1) % len(rows)
            self.selected = self.ALL_ROWS.index(rows[index])
        if inp.was_pressed(pygame.K_DOWN) or inp.was_pressed(pygame.K_s):
            index = (index + 1) % len(rows)
            self.selected = self.ALL_ROWS.index(rows[index])
        rects = self._row_rects(width, height)
        for key, rect in rects.items():
            if key in self.ACTIONS:
                button = self.buttons[key]
                button.poll(inp, rect)
                if button.hovered:
                    self.selected = self.ALL_ROWS.index(key)
                if button.activated(inp, rect):
                    return key
                continue
            if not self._row_enabled(key):
                self._pressed_row = (
                    None if self._pressed_row == key else self._pressed_row
                )
                continue
            if rect.collidepoint(inp.mouse_position):
                self.selected = self.ALL_ROWS.index(key)
                if inp.mouse_clicked(1):
                    self._pressed_row = key
                if inp.mouse_released(1):
                    if self._pressed_row == key:
                        direction = self._arrow_direction(
                            rect, inp.mouse_position, width, height
                        )
                        self._adjust(key, direction)
                    self._pressed_row = None
            elif self._pressed_row == key and (not inp.mouse_is_held(1)):
                self._pressed_row = None
        row = self.ALL_ROWS[self.selected]
        left = inp.was_pressed(pygame.K_LEFT) or inp.was_pressed(pygame.K_a)
        right = inp.was_pressed(pygame.K_RIGHT) or inp.was_pressed(pygame.K_d)
        enter = inp.was_pressed(pygame.K_RETURN) or inp.was_pressed(pygame.K_KP_ENTER)
        if row in self.ACTIONS:
            if enter:
                return row
        elif left or right or enter:
            direction = -1 if left else 1
            self._adjust(row, direction)
        if inp.was_pressed(pygame.K_ESCAPE):
            return "back"
        return None

    def _arrow_direction(
        self, rect: pygame.Rect, position, width: int, height: int
    ) -> int:
        scale = theme.ui_scale(width, height)
        left_arrow, right_arrow = self._arrow_rects(rect, scale)
        if left_arrow.collidepoint(position):
            return -1
        if right_arrow.collidepoint(position):
            return 1
        return 1

    def _arrow_rects(self, rect: pygame.Rect, scale: float):
        center_y = rect.y + rect.height // 2
        left = pygame.Rect(
            rect.right - theme.scaled(240, scale),
            center_y - theme.scaled(18, scale),
            theme.scaled(36, scale),
            theme.scaled(36, scale),
        )
        right = pygame.Rect(
            rect.right - theme.scaled(58, scale),
            center_y - theme.scaled(18, scale),
            theme.scaled(36, scale),
            theme.scaled(36, scale),
        )
        return (left, right)

    def _adjust(self, row: str, direction: int) -> None:
        cam, win, aud, m, diff, cr, ui = (
            self.settings.camera,
            self.settings.window,
            self.settings.audio,
            self.settings.match,
            self.settings.difficulty,
            self.settings.crosshair,
            self.settings.ui,
        )
        if row == "sensitivity":
            cam.mouse_sensitivity = round(
                max(
                    SENSITIVITY_MIN,
                    min(SENSITIVITY_MAX, cam.mouse_sensitivity + direction * 0.05),
                ),
                2,
            )
        elif row == "fov":
            cam.fov = max(FOV_MIN, min(FOV_MAX, cam.fov + direction * 2.0))
        elif row == "invert":
            cam.invert_y = not cam.invert_y
        elif row == "resolution":
            idx = (self._current_resolution_index() + direction) % len(
                RESOLUTION_PRESETS
            )
            win.width, win.height = RESOLUTION_PRESETS[idx]
        elif row in ("fullscreen", "vsync"):
            setattr(win, row, not getattr(win, row))
        elif row in ("master_volume", "effects_volume", "music_volume"):
            setattr(aud, row, round(_clamp01(getattr(aud, row) + direction * 0.05), 2))
        elif row == "music_enabled":
            aud.music_enabled = not aud.music_enabled
        elif row == "duration":
            idx = (DURATION_MODES.index(m.duration_mode) + direction) % len(
                DURATION_MODES
            )
            m.duration_mode = DURATION_MODES[idx]
        elif row == "custom_duration":
            m.custom_duration = max(
                15, min(600, int(m.custom_duration) + direction * 5)
            )
            m.duration_mode = "custom"
        elif row == "difficulty":
            idx = (DIFFICULTY_PRESETS.index(diff.preset) + direction) % len(
                DIFFICULTY_PRESETS
            )
            diff.preset = DIFFICULTY_PRESETS[idx]
            if diff.preset != "custom":
                prof = profile_for(diff)
                diff.radius_scale, diff.move_speed = (
                    prof.radius_scale,
                    prof.move_speed,
                )
                (
                    diff.spawn_interval_scale,
                    diff.max_active_delta,
                    diff.distance_scale,
                ) = (
                    prof.spawn_interval_scale,
                    prof.max_active_delta,
                    prof.distance_scale,
                )
        elif row == "crosshair":
            cur = cr.color.upper()
            idx = next(
                (i for i, (c, _) in enumerate(CROSSHAIR_PRESETS) if c.upper() == cur), 0
            )
            cr.color = CROSSHAIR_PRESETS[(idx + direction) % len(CROSSHAIR_PRESETS)][0]
        elif row == "fps":
            ui.show_fps = not ui.show_fps

    def value_for(self, row: str) -> str:
        s = self.settings
        cam, win, aud, m, diff = (s.camera, s.window, s.audio, s.match, s.difficulty)
        formatters = {
            "sensitivity": lambda: f"{cam.mouse_sensitivity:.2f}",
            "fov": lambda: f"{cam.fov:.0f}°",
            "invert": lambda: "SÍ" if cam.invert_y else "NO",
            "resolution": lambda: f"{win.width}×{win.height}",
            "fullscreen": lambda: "SÍ" if win.fullscreen else "NO",
            "vsync": lambda: "SÍ" if win.vsync else "NO",
            "master_volume": lambda: f"{aud.master_volume * 100:.0f}%",
            "effects_volume": lambda: f"{aud.effects_volume * 100:.0f}%",
            "music_volume": lambda: f"{aud.music_volume * 100:.0f}%",
            "music_enabled": lambda: "SÍ" if aud.music_enabled else "NO",
            "duration": lambda: (
                f"{m.duration_mode} s"
                if m.duration_mode != "custom"
                else "PERSONALIZADA"
            ),
            "custom_duration": lambda: f"{m.custom_duration} s",
            "difficulty": lambda: DIFFICULTY_LABELS.get(diff.preset, "—"),
            "crosshair": lambda: next(
                (
                    name.upper()
                    for col, name in CROSSHAIR_PRESETS
                    if col.upper() == s.crosshair.color.upper()
                ),
                "PERSONALIZADO",
            ),
            "fps": lambda: "SÍ" if s.ui.show_fps else "NO",
        }
        fn = formatters.get(row)
        return fn() if fn else ""

    def _row_rects(self, width: int, height: int) -> dict[str, pygame.Rect]:
        scale = theme.ui_scale(width, height)
        panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
        panel_h = min(height - theme.scaled(30, scale), theme.scaled(870, scale))
        x = (width - panel_w) / 2
        y = (height - panel_h) / 2
        left_x = int(x + theme.scaled(54, scale))
        right_x = int(x + theme.scaled(640, scale))
        top = int(y + theme.scaled(156, scale))
        row_h = theme.scaled(54, scale)
        col_w = int(theme.scaled(520, scale))
        rects: dict[str, pygame.Rect] = {}
        for index, key in enumerate(self.LEFT_ROWS):
            rects[key] = pygame.Rect(left_x, top + index * row_h, col_w, row_h)
        for index, key in enumerate(self.RIGHT_ROWS):
            rects[key] = pygame.Rect(right_x, top + index * row_h, col_w, row_h)
        action_w = theme.scaled(250, scale)
        action_h = theme.scaled(50, scale)
        action_y = int(y + panel_h - theme.scaled(132, scale))
        rects["apply"] = pygame.Rect(
            int(x + theme.scaled(54, scale)), action_y, action_w, action_h
        )
        rects["back"] = pygame.Rect(
            int(x + theme.scaled(54, scale) + action_w + theme.scaled(16, scale)),
            action_y,
            action_w,
            action_h,
        )
        return rects

    def _render_row(
        self, ui: UIRenderer, key: str, rect: pygame.Rect, scale: float, dt: float
    ) -> None:
        enabled = self._row_enabled(key)
        selected = self.ALL_ROWS[self.selected] == key
        hovered = enabled and rect.collidepoint(self._mouse_position)
        pressed = enabled and hovered and (self._pressed_row == key)
        self._hover[key].set_target(1.0 if enabled and (hovered or selected) else 0.0)
        hover = self._hover[key].update(dt)
        if not enabled:
            state = widgets.DISABLED
        elif pressed:
            state = widgets.PRESSED
        elif hovered or selected:
            state = widgets.HOVER
        else:
            state = widgets.NORMAL
        accent = theme.CYAN if key in self.LEFT_ROWS else theme.MAGENTA
        if state != widgets.DISABLED and (selected or hovered):
            widgets.draw_focus_glow(ui, rect, accent, hover, scale)
        fill = (0.0 if not enabled else 0.04 + 0.1 * hover) + (0.06 if pressed else 0.0)
        if fill > 0.0:
            ui.draw_rect(rect.x, rect.y, rect.width, rect.height - 4, accent, fill)
        ui.draw_rect(
            rect.x,
            rect.y,
            max(1.0, theme.scaled(3, scale)),
            rect.height - 4,
            accent if enabled else theme.DIM,
            0.95 if state in (widgets.HOVER, widgets.PRESSED) else 0.28,
        )
        widgets.shadow_text(
            ui,
            self.LABELS[key],
            rect.x + theme.scaled(16, scale),
            rect.y + theme.scaled(14, scale),
            theme.font("body", scale),
            theme.TEXT if state in (widgets.HOVER, widgets.PRESSED) else theme.MUTED,
            1.0 if enabled else 0.45,
        )
        value_color = (
            (accent if state in (widgets.HOVER, widgets.PRESSED) else theme.TEXT)
            if enabled
            else theme.DIM
        )
        if key != "custom_duration" or enabled:
            left_arrow, right_arrow = self._arrow_rects(rect, scale)
            widgets.draw_icon_button(
                ui,
                left_arrow,
                "‹",
                widgets.HOVER
                if left_arrow.collidepoint(self._mouse_position)
                else widgets.NORMAL,
                scale,
                value_color,
            )
            widgets.draw_icon_button(
                ui,
                right_arrow,
                "›",
                widgets.HOVER
                if right_arrow.collidepoint(self._mouse_position)
                else widgets.NORMAL,
                scale,
                value_color,
            )
        ui.draw_text(
            self.value_for(key),
            rect.right - theme.scaled(131, scale),
            rect.y + theme.scaled(15, scale),
            theme.font("body", scale),
            value_color,
            1.0,
            True,
            "center",
        )
        widgets.draw_divider(
            ui,
            rect.x,
            rect.y + rect.height - 4,
            rect.width,
            scale,
            theme.PANEL_LIGHT,
            0.65,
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
        ui.draw_rect(0, 0, width, height, theme.BG, 0.9)
        widgets.draw_animated_backdrop(ui, width, height, seconds, theme.CYAN, 0.35)
        widgets.draw_vignette(ui, width, height, 0.18)
        panel_w = min(width - theme.scaled(40, scale), theme.scaled(1240, scale))
        panel_h = min(height - theme.scaled(30, scale), theme.scaled(870, scale))
        x = (width - panel_w) / 2
        y = (height - panel_h) / 2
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
            x + theme.scaled(42, scale),
            y + theme.scaled(22, scale),
            "SISTEMA // CONFIGURACIÓN",
            scale,
            theme.CYAN,
            filled=True,
        )
        widgets.shadow_text(
            ui,
            "CONFIGURACIÓN",
            x + theme.scaled(42, scale),
            y + theme.scaled(46, scale),
            theme.font("title", scale),
            theme.TEXT,
            1.0,
            True,
        )
        ui.draw_text(
            "CÁMARA, VENTANA, AUDIO, PARTIDA Y RETÍCULA · LOS CAMBIOS SE GUARDAN AL VOLVER",
            x + theme.scaled(44, scale),
            y + theme.scaled(96, scale),
            theme.font("caption", scale),
            theme.MUTED,
            0.95,
        )
        widgets.draw_section_header(
            ui,
            x + theme.scaled(56, scale),
            y + theme.scaled(124, scale),
            theme.scaled(520, scale),
            "CONTROLES Y VENTANA",
            scale,
            theme.CYAN,
        )
        widgets.draw_section_header(
            ui,
            x + theme.scaled(642, scale),
            y + theme.scaled(124, scale),
            theme.scaled(520, scale),
            "AUDIO Y PARTIDA",
            scale,
            theme.MAGENTA,
        )
        rects = self._row_rects(width, height)
        for key in (*self.LEFT_ROWS, *self.RIGHT_ROWS):
            self._render_row(ui, key, rects[key], scale, dt)
        for key in self.ACTIONS:
            button = self.buttons[key]
            rect = rects[key]
            selected = self.ALL_ROWS[self.selected] == key
            state = button.state
            if state == widgets.NORMAL and selected:
                state = widgets.HOVER
            active = state in (widgets.HOVER, widgets.PRESSED)
            self._hover[key].set_target(1.0 if active else 0.0)
            hover = self._hover[key].update(dt)
            accent = theme.CYAN if key == "apply" else theme.MAGENTA
            variant = widgets.PRIMARY if key == "apply" else widgets.SECONDARY
            if active:
                widgets.draw_focus_glow(ui, rect, accent, hover, scale)
            widgets.draw_button(
                ui,
                rect,
                button.label,
                state,
                scale,
                accent=accent,
                variant=variant,
                hover=hover,
                align="center",
                trailing=False,
                label_size=theme.font("body", scale),
            )
        ui.draw_text(
            "FLECHAS AJUSTAR   ·   ENTER CAMBIAR   ·   FLECHAS NAVEGAR   ·   ESC GUARDAR Y VOLVER",
            x + panel_w / 2,
            y + panel_h - theme.scaled(24, scale),
            theme.font("caption", scale),
            theme.DIM,
            0.95,
            align="center",
        )
        ui.draw_text(
            "Los volúmenes y la música se aplican en tiempo real.",
            x + panel_w / 2,
            y + panel_h - theme.scaled(46, scale),
            theme.font("micro", scale),
            theme.DIM,
            0.8,
            align="center",
        )


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
