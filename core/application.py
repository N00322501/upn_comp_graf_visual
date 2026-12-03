from __future__ import annotations

import logging
import math
import sys
import time
import uuid

import pygame
from gameplay.difficulty import difficulty_label, profile_for
from ui.animation import ScreenFade

from audio.audio_manager import AudioManager
from camera.camera import FPSCamera
from config.defaults import (
    MIN_WINDOW_SIZE,
    RESOLUTION_PRESETS,
    SHADERS_DIR,
    TARGET_FPS,
    WINDOW_CAPTION,
    Settings,
)
from config.settings import load_settings, save_settings
from core.states import GameState, StateMachine
from entities.target_manager import TargetManager
from gameplay.effects import Effects
from gameplay.objectives import OptionalObjectiveController
from gameplay.session import MatchSession, MatchSummary
from gameplay.weapon import Weapon
from graphics.context import GraphicsContext, GraphicsError, drain_gl_errors
from graphics.renderer import SceneRenderer
from graphics.shader import ShaderError
from graphics.ui_renderer import UIRenderer
from input.input_manager import InputManager
from modes.base import ModeContext, ModeFrame
from modes.registry import create_mode
from storage.database import RecordStore, RecordUpdate
from ui.game_flow import CountdownOverlay, MatchSetupMenu, ResultsMenu
from ui.hud import Hud
from ui.menu import MainMenu, PauseMenu, SettingsMenu
from ui.mode_select import ModeSelectionMenu
from ui.statistics import StatisticsMenu

log = logging.getLogger(__name__)
RESIZE_DEBOUNCE_SECONDS = 0.25
TOAST_SECONDS = 2.6
MAX_FRAME_SECONDS = 0.05
IGNORED_RESIZE_BELOW = (320, 180)

def _desktop_work_area() -> tuple[int, int] | None:
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
            width = int(rect.right - rect.left)
            height = int(rect.bottom - rect.top)
            if width > 0 and height > 0:
                return (width, height)
    except Exception:
        log.debug('No se pudo consultar el área de trabajo del escritorio', exc_info=True)
    return None

class Application:

    def __init__(self) -> None:
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        pygame.font.init()
        pygame.display.set_caption(WINDOW_CAPTION)
        self.settings: Settings = load_settings()
        self._fit_window_to_work_area()
        self.state = StateMachine(GameState.INITIALIZING)
        self.clock = pygame.time.Clock()
        self.context = GraphicsContext()
        self.context.create(self.settings.window)
        self.renderer: SceneRenderer | None = None
        self.ui: UIRenderer | None = None
        try:
            self._create_renderers()
        except Exception:
            self.context.close()
            pygame.quit()
            raise
        self.input = InputManager()
        self.input.set_window_size(*self._ui_size())
        self.camera = FPSCamera(fov=self.settings.camera.fov)
        self.targets = TargetManager(self.settings.targets)
        self.effects = Effects()
        self.weapon = Weapon(self.settings.shooting)
        self.objective = OptionalObjectiveController(
            self.settings.match.optional_objective
        )
        self.audio = AudioManager(self.settings.audio)
        self.audio.initialize()
        self.records = RecordStore()
        self.main_menu = MainMenu()
        self.pause_menu = PauseMenu()
        self.hud = Hud()
        self.settings_menu = SettingsMenu(self.settings)
        self.mode_selection = ModeSelectionMenu(self.settings, self.records)
        self.match_setup = MatchSetupMenu(self.settings)
        self.statistics_menu = StatisticsMenu(self.records)
        self.countdown_overlay = CountdownOverlay()
        self.results_menu = ResultsMenu()
        self._settings_origin = GameState.MAIN_MENU
        self._countdown_origin = GameState.MODE_SELECTION
        self.session: MatchSession | None = None
        self.mode = None
        self._mode_context: ModeContext | None = None
        self._last_summary: MatchSummary | None = None
        self._last_record = None
        self._run_id = ''
        self._countdown_total = 0.0
        self._countdown_remaining = 0.0
        self._countdown_tick = 0
        self._last_menu_state: GameState | None = None
        self._last_menu_selection: int | None = None
        self._applied_display = self._desired_display()
        self._time = 0.0
        self._fps = 0.0
        self._toast_text = ''
        self._toast_deadline = 0.0
        self._help_visible = False
        self._pending_resize_at: float | None = None
        self._pending_resize_size: tuple[int, int] | None = None
        self._exit_code = 0
        self.fade = ScreenFade()
        self._fade_state = GameState.INITIALIZING
        self._frame_dt = 0.0
        self._last_history: list = []
        log.info('Aplicación lista: %dx%d, fullscreen=%s, vsync=%s', self.context.width, self.context.height, self.context.fullscreen, self.context.vsync_active)

    def run(self) -> int:
        if not self.state.transition(GameState.MAIN_MENU):
            self._exit_code = 1
            self._shutdown()
            return self._exit_code
        try:
            while self.state.state is not GameState.EXITING:
                dt = min(self.clock.tick(TARGET_FPS) / 1000.0, MAX_FRAME_SECONDS)
                self._time += dt
                self._frame_dt = dt
                self._update_fps(dt)
                events = pygame.event.get()
                self.input.process_events(events)
                self._handle_window_events()
                self._handle_global_hotkeys()
                if self.state.state is GameState.EXITING:
                    break
                self._update(dt)
                self._advance_transition(dt)
                self._render()
                pygame.display.flip()
            self._shutdown()
            return self._exit_code
        except (GraphicsError, ShaderError, pygame.error, OSError) as exc:
            log.exception('Fallo irrecuperable durante la ejecución')
            self._exit_code = 1
            self._shutdown()
            raise
        except Exception:
            log.exception('Error inesperado en el bucle principal')
            self._exit_code = 1
            self._shutdown()
            return self._exit_code

    def _update_fps(self, dt: float) -> None:
        if dt <= 0.0:
            return
        instant = 1.0 / dt
        self._fps = instant if self._fps <= 0.0 else self._fps * 0.9 + instant * 0.1

    def _advance_transition(self, dt: float) -> None:
        if self.state.state is not self._fade_state:
            self._fade_state = self.state.state
            self.fade.enter()
            return
        self.fade.update(dt)

    def _transition(self, callback) -> None:
        self.fade.begin(callback)

    def _handle_window_events(self) -> None:
        if self.input.quit_requested:
            self._request_exit()
            return
        if self.input.focus_lost and self.state.state is GameState.PLAYING:
            self._pause()
        size = self.input.consume_resize()
        if size is not None and (not self.settings.window.fullscreen):
            width, height = size
            if width >= IGNORED_RESIZE_BELOW[0] and height >= IGNORED_RESIZE_BELOW[1]:
                self._pending_resize_size = (width, height)
                self._pending_resize_at = time.perf_counter() + RESIZE_DEBOUNCE_SECONDS
        elif self.settings.window.fullscreen:
            self._pending_resize_at = None
            self._pending_resize_size = None
        if self._pending_resize_at is not None and time.perf_counter() >= self._pending_resize_at:
            pending = self._pending_resize_size
            self._pending_resize_at = None
            self._pending_resize_size = None
            if pending is not None and pending != (self.context.width, self.context.height):
                width = max(MIN_WINDOW_SIZE[0], pending[0])
                height = max(MIN_WINDOW_SIZE[1], pending[1])
                self.settings.window.width = width
                self.settings.window.height = height
                self._rebuild_display('ventana redimensionada')

    def _handle_global_hotkeys(self) -> None:
        if self.state.state is GameState.EXITING:
            return
        if self.input.was_pressed(pygame.K_F1) and self.state.state in (GameState.PLAYING, GameState.PAUSED):
            self._help_visible = not self._help_visible
        elif self.input.was_pressed(pygame.K_F3):
            self.settings.ui.show_fps = not self.settings.ui.show_fps
            self._toast(f"FPS {('visibles' if self.settings.ui.show_fps else 'ocultos')}")
        elif self.input.was_pressed(pygame.K_F9):
            self.settings.window.vsync = not self.settings.window.vsync
            self._rebuild_display(f"VSync {('activado' if self.settings.window.vsync else 'desactivado')}")
        elif self.input.was_pressed(pygame.K_F10):
            self._cycle_resolution()
        elif self.input.was_pressed(pygame.K_F11):
            self.settings.window.fullscreen = not self.settings.window.fullscreen
            self._rebuild_display(f"pantalla completa {('activada' if self.settings.window.fullscreen else 'desactivada')}")

    def _cycle_resolution(self) -> None:
        window = self.settings.window
        current = (window.width, window.height)
        nearest = min(range(len(RESOLUTION_PRESETS)), key=lambda index: abs(RESOLUTION_PRESETS[index][0] - current[0]) + abs(RESOLUTION_PRESETS[index][1] - current[1]))
        window.width, window.height = RESOLUTION_PRESETS[(nearest + 1) % len(RESOLUTION_PRESETS)]
        label = f'Resolución {window.width}×{window.height}'
        if window.fullscreen:
            self._toast(f'{label} (se aplicará al salir de pantalla completa)')
        else:
            self._rebuild_display(label)

    def _update(self, dt: float) -> None:
        if self.fade.active:
            return
        self.camera.fov = self.settings.camera.fov
        current = self.state.state
        width, height = self._ui_size()
        if current is GameState.MAIN_MENU:
            action = self.main_menu.update(self.input, width, height)
            self._menu_feedback(self.main_menu, action)
            if action:
                self._transition(lambda: self._main_menu_action(action))
        elif current is GameState.MODE_SELECTION:
            action = self.mode_selection.update(self.input, width, height)
            self._menu_feedback(self.mode_selection, action)
            if action:
                self._transition(lambda: self._mode_selection_action(action))
        elif current is GameState.MATCH_SETUP:
            action = self.match_setup.update(self.input, width, height)
            self._menu_feedback(self.match_setup, action)
            if action:
                self._transition(lambda: self._setup_action(action))
        elif current is GameState.STATISTICS:
            action = self.statistics_menu.update(self.input, width, height)
            self._menu_feedback(self.statistics_menu, action)
            if action:
                self._transition(lambda: self._statistics_action(action))
        elif current is GameState.COUNTDOWN:
            self._update_countdown(dt)
        elif current is GameState.PLAYING:
            self._update_playing(dt)
        elif current is GameState.PAUSED:
            action = self.pause_menu.update(self.input, width, height)
            self._menu_feedback(self.pause_menu, action)
            if action:
                self._transition(lambda: self._pause_action(action))
        elif current is GameState.RESULTS:
            action = self.results_menu.update(self.input, width, height)
            self._menu_feedback(self.results_menu, action)
            if action:
                self._transition(lambda: self._results_action(action))
        elif current is GameState.SETTINGS:
            action = self.settings_menu.update(self.input, width, height)
            self.audio.apply_settings(self.settings.audio)
            self._menu_feedback(self.settings_menu, action)
            if action in ('back', 'apply'):
                self._transition(self._leave_settings)

    def _menu_feedback(self, menu, action: str | None) -> None:
        state = self.state.state
        selected = getattr(menu, 'selected', None)
        if state is not self._last_menu_state:
            self._last_menu_state = state
            self._last_menu_selection = selected
        elif selected is not None and self._last_menu_selection is not None and (selected != self._last_menu_selection):
            self._last_menu_selection = selected
            self.audio.play('menu_move')
        if action:
            self.audio.play('menu_select')

    def _main_menu_action(self, action: str) -> None:
        if action == 'play':
            self._start_match(GameState.MAIN_MENU)
        elif action == 'training':
            self._enter_mode_selection()
        elif action == 'stats':
            self._enter_statistics()
        elif action == 'settings':
            self._enter_settings(GameState.MAIN_MENU)
        elif action == 'exit':
            self._request_exit()

    def _enter_mode_selection(self) -> None:
        if not self.state.transition(GameState.MODE_SELECTION):
            return
        self.mode_selection.sync_from_settings()
        self.camera.reset()
        self.session = None
        self.mode = None
        self._mode_context = None
        self._help_visible = False
        self._reset_combat()
        self.input.release_mouse()

    def _mode_selection_action(self, action: str) -> None:
        if action == 'start':
            self._start_match(GameState.MODE_SELECTION)
        elif action == 'setup':
            save_settings(self.settings)
            self._enter_match_setup()
        elif action == 'back':
            save_settings(self.settings)
            self._return_to_menu()

    def _enter_match_setup(self) -> None:
        if not self.state.transition(GameState.MATCH_SETUP):
            return
        self.camera.reset()
        self.session = None
        self.mode = None
        self._mode_context = None
        self._help_visible = False
        self._reset_combat()
        self.input.release_mouse()

    def _setup_action(self, action: str) -> None:
        if action == 'start':
            self._start_match(GameState.MATCH_SETUP)
        elif action == 'settings':
            save_settings(self.settings)
            self._enter_settings(GameState.MATCH_SETUP)
        elif action == 'back':
            save_settings(self.settings)
            self._enter_mode_selection()

    def _enter_statistics(self) -> None:
        if not self.state.transition(GameState.STATISTICS):
            return
        self.statistics_menu.selected = 0
        self.input.release_mouse()

    def _statistics_action(self, action: str) -> None:
        if action == 'training':
            self._enter_mode_selection()
        elif action == 'back':
            self._return_to_menu()

    def _start_match(self, origin: GameState=GameState.MODE_SELECTION) -> None:
        self._countdown_origin = origin
        if not self.state.transition(GameState.COUNTDOWN):
            return
        save_settings(self.settings)
        self._last_summary = None
        self._last_record = None
        self._last_history = []
        self._run_id = uuid.uuid4().hex
        profile = profile_for(self.settings.difficulty)
        mode = create_mode(self.settings.modes.selected, self.settings.modes)
        rules = mode.build_rules(self.settings, profile)
        self.targets.apply_settings(rules.target_settings)
        self._reset_combat()
        self.camera.reset()
        is_training = origin in (GameState.MODE_SELECTION, GameState.MATCH_SETUP)
        max_errors = self.settings.match.max_errors if is_training else None
        self.objective.reset(self.settings.match.optional_objective)
        self.session = MatchSession(
            rules.scoring,
            duration=rules.duration,
            difficulty=profile.label,
            difficulty_key=profile.key,
            max_errors=max_errors,
        )
        self.mode = mode
        self._mode_context = ModeContext(settings=self.settings, targets=self.targets, session=self.session, effects=self.effects, rules=rules)
        self._countdown_total = max(1.0, float(self.settings.match.countdown))
        self._countdown_remaining = self._countdown_total
        self._countdown_tick = int(math.ceil(self._countdown_total))
        self.audio.play('countdown')
        self._help_visible = False
        self.input.release_mouse()

    def _update_countdown(self, dt: float) -> None:
        if self.input.was_pressed(pygame.K_ESCAPE):
            self._cancel_countdown()
            return
        self._countdown_remaining = max(0.0, self._countdown_remaining - max(0.0, float(dt)))
        tick = int(math.ceil(self._countdown_remaining))
        if tick != self._countdown_tick and tick > 0:
            self._countdown_tick = tick
            self.audio.play('countdown')
        if self._countdown_remaining <= 0.0:
            self._begin_match()

    def _begin_match(self) -> None:
        if self.session is None:
            self._cancel_countdown()
            return
        self.session.start()
        if self.mode is not None and self._mode_context is not None:
            self.mode.initialize(self._mode_context)
        self.audio.play('start')
        self._enter_playing()

    def _cancel_countdown(self) -> None:
        self.session = None
        self.mode = None
        self._mode_context = None
        self._countdown_remaining = 0.0
        target = self._countdown_origin
        if not self.state.can_transition(target):
            target = GameState.MODE_SELECTION
        if self.state.transition(target):
            self._help_visible = False
            self._reset_combat()
            if target is GameState.MODE_SELECTION:
                self.mode_selection.sync_from_settings()
            self.input.release_mouse()

    def _results_action(self, action: str) -> None:
        if action == 'repeat':
            self._start_match(self._countdown_origin)
        elif action == 'setup':
            self._enter_match_setup()
        elif action == 'menu':
            self._return_to_menu()
        elif action == 'exit':
            self._request_exit()

    def _pause_action(self, action: str) -> None:
        if action == 'resume':
            self._enter_playing()
        elif action == 'restart':
            self._start_match(self._countdown_origin)
        elif action == 'settings':
            self._enter_settings(GameState.PAUSED)
        elif action == 'menu':
            self._return_to_menu()
        elif action == 'exit':
            self._request_exit()

    def _return_to_menu(self) -> None:
        if not self.state.transition(GameState.MAIN_MENU):
            return
        self._help_visible = False
        self.session = None
        self.mode = None
        self._mode_context = None
        self._last_summary = None
        self._last_record = None
        self._last_history = []
        self._reset_combat()
        self.input.release_mouse()

    def _reset_combat(self) -> None:
        self.targets.reset()
        self.effects.clear()
        self.weapon.reset()
        self.objective.reset()

    def _update_playing(self, dt: float) -> None:
        if self.session is None or self.mode is None or self._mode_context is None:
            self._return_to_menu()
            return
        if self.input.captured:
            dx, dy = self.input.mouse_delta
            if dx or dy:
                self.camera.look(dx, dy, self.settings.camera.mouse_sensitivity, self.settings.camera.invert_y)
        if self.input.was_pressed(pygame.K_ESCAPE):
            self._help_visible = False
            self._pause()
            return
        self.objective.update(dt, self.targets)
        self.session.score_scale = self.objective.score_multiplier
        self._mode_context.freeze_targets = self.objective.time_frozen
        if self.session.update(
            dt, finalize=False, freeze_time=self.objective.time_frozen
        ):
            self._finish_match(failed=self.session.error_limit_exceeded)
            return
        if self.input.captured and (not self._help_visible):
            move_left = self.input.is_held(pygame.K_a) or self.input.is_held(pygame.K_LEFT)
            move_right = self.input.is_held(pygame.K_d) or self.input.is_held(pygame.K_RIGHT)
            self.camera.strafe(float(move_right) - float(move_left), dt)
        else:
            self.camera.strafe(0.0, dt)
        self.camera.update_shake(dt)
        self.weapon.update(dt)
        if self._mode_context.rules.weapon_enabled and self.input.captured and (not self._help_visible) and self.input.mouse_is_held(1):
            report = self.weapon.try_fire(
                self.camera.position,
                self.camera.forward,
                self.targets.targets,
                self.effects,
                cooldown_scale=self.objective.cooldown_multiplier,
            )
            if report is not None:
                self.audio.play('shot')
                if report.hit:
                    self.audio.play('impact')
                if report.destroyed:
                    self.audio.play('destroy')
                shot_event = self.mode.handle_shot(report, self._mode_context)
                hit_target = (
                    next(
                        (
                            t
                            for t in self.targets.targets
                            if t.id == report.target_id
                        ),
                        None,
                    )
                    if report.target_id
                    else None
                )
                if (
                    shot_event is not None
                    and shot_event.hit
                    and hit_target is not None
                    and int(getattr(hit_target, 'reward_cluster_id', 0) or 0) == 0
                ):
                    is_center = float(getattr(report, 'precision', 0.0)) >= 0.62
                    sub = (
                        'CENTRO'
                        if is_center
                        else f'COMBO ×{shot_event.combo}'
                        if shot_event.combo >= 5
                        else ''
                    )
                    pop_col = (
                        (255, 208, 56)
                        if is_center
                        else (217, 70, 239)
                        if shot_event.combo >= 5
                        else (0, 229, 255)
                    )
                    self.effects.popup(
                        hit_target.position,
                        f'+{shot_event.points}',
                        color=pop_col,
                        subtext=sub,
                        scale_mult=1.18 if is_center else 1.0,
                    )
                for snd in self.objective.on_shot(
                    report,
                    hit_target,
                    self.camera.position,
                    self.targets,
                    self.session,
                    self.effects,
                ):
                    self.audio.play(snd)
                shake_amp, shake_dur = self.objective.pop_shake()
                if shake_amp > 0.0:
                    self.camera.add_shake(shake_amp, shake_dur)
                banner = self.objective.pop_banner()
                if banner:
                    self._toast(banner)
        frame = ModeFrame(origin=self.camera.position, forward=self.camera.forward, right=self.camera.right, up=self.camera.up, fov=self.camera.fov, aspect=self.context.width / max(1, self.context.height))
        self.mode.update(dt, self._mode_context, frame)
        if not self._mode_context.rules.weapon_enabled:
            for snd in self.objective.on_tracking_step(
                dt,
                self._mode_context.locked_target,
                self.camera.position,
                self.targets,
                self.session,
                self.effects,
            ):
                self.audio.play(snd)
            shake_amp, shake_dur = self.objective.pop_shake()
            if shake_amp > 0.0:
                self.camera.add_shake(shake_amp, shake_dur)
            banner = self.objective.pop_banner()
            if banner:
                self._toast(banner)
        for event in self._mode_context.events:
            self.audio.play(event)
        self._mode_context.events.clear()
        if self.session.error_limit_exceeded:
            self._finish_match(failed=True)

    def _mode_report(self):
        if self.mode is None or self._mode_context is None:
            return None
        return self.mode.render(self._mode_context)

    def _finish_match(self, failed: bool = False) -> None:
        if self.session is None:
            return
        if failed:
            self.session.fail()
        else:
            if self.mode is not None and self._mode_context is not None:
                self.mode.finish(self._mode_context)
            self.session.finish()
        mode_report = None
        if self.mode is not None and self._mode_context is not None:
            mode_report = self.mode.results(self._mode_context)
        summary = self.session.summary(
            mode_report,
            objective_label=self.objective.spec.label if self.objective.enabled else '',
            objective_completions=self.objective.completions,
            objective_bonus=self.objective.bonus_points,
        )
        self._last_summary = summary
        mode_key = mode_report.key if mode_report is not None else 'general'
        mode_label = mode_report.label if mode_report is not None else 'PARTIDA RÁPIDA'
        try:
            self._last_history = self.records.history_for(mode_key, summary.difficulty_key, 8)
        except Exception:
            log.exception('No se pudo leer el historial para los resultados')
            self._last_history = []
        if summary.failed:
            existing = self.records.for_mode(mode_key, summary.difficulty_key)
            self._last_record = (
                RecordUpdate(
                    key=mode_key,
                    label=mode_label,
                    is_new_record=False,
                    previous_best=int(existing.best_points),
                    best_points=int(existing.best_points),
                    plays=int(existing.plays),
                    difficulty_key=summary.difficulty_key,
                    difficulty_label=summary.difficulty,
                    best_accuracy=float(existing.best_accuracy),
                    best_combo=int(existing.best_combo),
                    best_reaction=float(existing.best_reaction),
                )
                if existing is not None
                else None
            )
            self.audio.play('escape')
            self.audio.play('finish')
        else:
            self._last_record = self.records.record_match(mode_key, mode_label, summary.stats.points, summary.stats.accuracy, summary.stats.max_combo, summary.stats.best_reaction, summary.duration, summary.difficulty, shots=summary.stats.shots, hits=summary.stats.hits, misses=summary.stats.misses, escaped=summary.stats.escaped, difficulty_key=summary.difficulty_key, run_id=self._run_id or None)
            self.audio.play('finish')
            if self._last_record is not None and self._last_record.is_new_record and (not self._last_record.duplicate):
                self.audio.play('record')
        if self.state.transition(GameState.RESULTS):
            self._help_visible = False
            self.results_menu.selected = 0
            self.input.release_mouse()

    def _enter_playing(self) -> None:
        if not self.state.transition(GameState.PLAYING):
            return
        self._help_visible = False
        self.input.flush_motion()
        self.input.capture_mouse()
        hint = self.mode.play_hint if self.mode is not None else 'CLIC IZQUIERDO PARA DISPARAR · ESC PAUSA Y LIBERA'
        self._toast(hint)

    def _pause(self) -> None:
        if self.state.transition(GameState.PAUSED):
            self.camera.stop_motion()
            self.input.release_mouse()

    def _enter_settings(self, origin: GameState) -> None:
        self._settings_origin = origin
        self.settings_menu = SettingsMenu(self.settings)
        if self.state.transition(GameState.SETTINGS):
            self.input.release_mouse()

    def _leave_settings(self) -> None:
        self.camera.fov = self.settings.camera.fov
        self.audio.apply_settings(self.settings.audio)
        save_settings(self.settings)
        if self._desired_display() != self._applied_display:
            self._rebuild_display('ajustes de ventana')
        target = self._settings_origin
        if not self.state.transition(target):
            self.state.transition(GameState.MAIN_MENU)
        if self.state.state is GameState.MODE_SELECTION:
            self.mode_selection.sync_from_settings()
        if self.state.state is not GameState.PLAYING:
            self.input.release_mouse()

    def _request_exit(self) -> None:
        if self.state.state is not GameState.EXITING:
            if not self.state.transition(GameState.EXITING):
                log.error('No se pudo entrar en EXITING desde %s', self.state.state.name)

    def _fit_window_to_work_area(self) -> None:
        window = self.settings.window
        if window.fullscreen:
            return
        area = _desktop_work_area()
        if area is None:
            return
        max_width = max(MIN_WINDOW_SIZE[0], area[0] - 16)
        max_height = max(MIN_WINDOW_SIZE[1], area[1] - 48)
        width = min(int(window.width), max_width)
        height = min(int(window.height), max_height)
        if (width, height) != (int(window.width), int(window.height)):
            log.info('Ventana ajustada de %dx%d a %dx%d para caber en el escritorio', window.width, window.height, width, height)
            window.width = width
            window.height = height

    def _ui_size(self) -> tuple[int, int]:
        width, height = (self.context.width, self.context.height)
        if width <= 0 or height <= 0 or self.settings.window.fullscreen:
            return (width, height)
        try:
            window_width, window_height = pygame.display.get_window_size()
        except pygame.error:
            return (width, height)
        if 0 < window_width <= width and 0 < window_height <= height:
            return (int(window_width), int(window_height))
        return (width, height)

    def _desired_display(self) -> tuple[int, int, bool, bool]:
        window = self.settings.window
        return (int(window.width), int(window.height), bool(window.fullscreen), bool(window.vsync))

    def _rebuild_display(self, reason: str) -> None:
        log.info('Recreando ventana/contexto: %s', reason)
        self._fit_window_to_work_area()
        previous = self._applied_display
        desired = self._desired_display()
        was_playing = self.state.state is GameState.PLAYING
        self.input.release_mouse()
        try:
            self._dispose_renderers()
        except Exception:
            log.exception('Fallo liberando recursos GL antes de recrear el contexto')
            self.renderer = None
            self.ui = None
        try:
            self.context.recreate(self.settings.window)
            self._create_renderers()
        except Exception as first_error:
            log.exception('Fallo al reconstruir el contexto; se restaura la configuración anterior')
            window = self.settings.window
            window.width, window.height, window.fullscreen, window.vsync = previous
            try:
                self.context.recreate(window)
                self._create_renderers()
            except Exception as second_error:
                raise GraphicsError(f'No se pudo restaurar el contexto OpenGL tras un fallo: {second_error}') from first_error
            self._applied_display = previous
            self._toast('No se pudo aplicar el cambio de ventana')
        else:
            self._applied_display = desired
            label = reason[:1].upper() + reason[1:]
            self._toast(label)
        self.input.set_window_size(*self._ui_size())
        if was_playing and self.state.state is GameState.PLAYING:
            self.input.flush_motion()
            self.input.capture_mouse()

    def _create_renderers(self) -> None:
        self.renderer = SceneRenderer(SHADERS_DIR)
        try:
            self.ui = UIRenderer(SHADERS_DIR, self.context.width, self.context.height)
        except Exception:
            self.renderer.dispose()
            self.renderer = None
            raise
        drain_gl_errors('creación de recursos de escena e interfaz')

    def _dispose_renderers(self) -> None:
        if self.ui is not None:
            self.ui.dispose()
            self.ui = None
        if self.renderer is not None:
            self.renderer.dispose()
            self.renderer = None

    def _toast(self, text: str) -> None:
        self._toast_text = text
        self._toast_deadline = time.perf_counter() + TOAST_SECONDS

    def _render(self) -> None:
        draw_width, draw_height = (self.context.width, self.context.height)
        width, height = self._ui_size()
        if draw_width <= 0 or draw_height <= 0 or width <= 0 or (height <= 0) or (self.renderer is None) or (self.ui is None):
            return
        self.renderer.begin_frame(draw_width, draw_height)
        self.renderer.render(self.camera, self._time, draw_width, draw_height, self.targets.targets, self.effects)
        self.ui.begin(width, height)
        current = self.state.state
        mode_report = self._mode_report() if current in (GameState.PLAYING, GameState.PAUSED) else None
        objective_hud = (
            self.objective.hud_state(self.session, self.targets)
            if current in (GameState.PLAYING, GameState.PAUSED)
            and self.session is not None
            else None
        )
        if current is GameState.PLAYING:
            self.hud.render(self.ui, width, height, self.settings, self._fps, self.context.info, self.weapon.feedback, self.targets.visible_active_count, self.session, mode_report, dt=self._frame_dt, seconds=self._time, objective_hud=objective_hud, camera=self.camera, popups=self.effects.popups)
        elif current is GameState.PAUSED:
            self.hud.render(self.ui, width, height, self.settings, self._fps, self.context.info, self.weapon.feedback, self.targets.visible_active_count, self.session, mode_report, dt=self._frame_dt, seconds=self._time, objective_hud=objective_hud, camera=self.camera, popups=self.effects.popups)
            self.pause_menu.render(self.ui, width, height, seconds=self._time, session=self.session, mode_report=mode_report, dt=self._frame_dt)
        elif current is GameState.MODE_SELECTION:
            self.mode_selection.render(self.ui, width, height, seconds=self._time, dt=self._frame_dt)
        elif current is GameState.MATCH_SETUP:
            self.match_setup.render(self.ui, width, height, seconds=self._time, dt=self._frame_dt)
        elif current is GameState.STATISTICS:
            self.statistics_menu.render(self.ui, width, height, seconds=self._time, dt=self._frame_dt)
        elif current is GameState.COUNTDOWN:
            self.countdown_overlay.render(
                self.ui,
                width,
                height,
                self._countdown_remaining,
                self.session.duration if self.session is not None else self.settings.match.duration_seconds,
                self.session.difficulty if self.session is not None else difficulty_label(self.settings.difficulty),
                self.mode.label if self.mode is not None else '',
                max_errors=self.session.max_errors if self.session is not None else None,
            )
        elif current is GameState.RESULTS:
            if self._last_summary is not None:
                self.results_menu.render(self.ui, width, height, self._last_summary, record=self._last_record, seconds=self._time, dt=self._frame_dt, history=self._last_history)
        elif current is GameState.MAIN_MENU:
            self.main_menu.render(self.ui, width, height, self.settings, self.context.info, self._fps, records=self.records, seconds=self._time, dt=self._frame_dt)
        elif current is GameState.SETTINGS:
            self.settings_menu.render(self.ui, width, height, seconds=self._time, dt=self._frame_dt)
        if self._help_visible and current in (GameState.PLAYING, GameState.PAUSED):
            self.hud.render_help(self.ui, width, height, self.context.info, mode_report)
        self.fade.overlay(self.ui, width, height)
        self._render_toast()
        self.ui.end()

    def _render_toast(self) -> None:
        remaining = self._toast_deadline - time.perf_counter()
        if remaining <= 0.0 or self.ui is None:
            return
        alpha = 1.0 if remaining > 0.45 else max(0.0, remaining / 0.45)
        width, height = self._ui_size()
        self.hud.render_toast(self.ui, width, height, self._toast_text, alpha)

    def _shutdown(self) -> None:
        log.info('Cerrando aplicación')
        try:
            self.input.release_mouse()
        except Exception:
            log.exception('Fallo liberando el mouse')
        try:
            save_settings(self.settings)
        except Exception:
            log.exception('Fallo guardando la configuración')
        try:
            self._dispose_renderers()
        except Exception:
            log.exception('Fallo liberando recursos gráficos')
        try:
            self.records.close()
        except Exception:
            log.exception('Fallo cerrando la base de datos')
        try:
            self.audio.shutdown()
        except Exception:
            log.exception('Fallo cerrando el audio')
        try:
            self.context.close()
        except Exception:
            log.exception('Fallo cerrando el contexto')
        try:
            pygame.quit()
        except Exception:
            log.exception('Fallo cerrando pygame')
