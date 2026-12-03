from __future__ import annotations

import logging

import pygame

log = logging.getLogger(__name__)
_WINDOWFOCUSLOST = getattr(pygame, "WINDOWFOCUSLOST", -1)
_WINDOWSIZECHANGED = getattr(pygame, "WINDOWSIZECHANGED", -1)


class InputManager:
    def __init__(self) -> None:
        self.keys_held: set[int] = set()
        self.keys_pressed: set[int] = set()
        self.mouse_buttons: set[int] = set()
        self.mouse_pressed: set[int] = set()
        self.mouse_released_buttons: set[int] = set()
        self.mouse_delta: tuple[float, float] = (0.0, 0.0)
        self.mouse_position: tuple[int, int] = (0, 0)
        self.mouse_press_position: tuple[int, int] = (0, 0)
        self.mouse_release_position: tuple[int, int] = (0, 0)
        self.wheel = 0
        self.quit_requested = False
        self.focus_lost = False
        self.resized_to: tuple[int, int] | None = None
        self.captured = False
        self._relative_mode = False
        self._suppress_delta = True
        self._window_size = (1920, 1080)

    def set_window_size(self, width: int, height: int) -> None:
        self._window_size = (max(1, width), max(1, height))

    def process_events(self, events: list[pygame.event.Event]) -> None:
        self.keys_pressed.clear()
        self.mouse_pressed.clear()
        self.mouse_released_buttons.clear()
        self.wheel = 0
        self.focus_lost = False
        self.quit_requested = False
        self.mouse_position = pygame.mouse.get_pos()
        for event in events:
            if event.type == pygame.QUIT:
                self.quit_requested = True
            elif event.type == pygame.KEYDOWN:
                self.keys_held.add(event.key)
                self.keys_pressed.add(event.key)
            elif event.type == pygame.KEYUP:
                self.keys_held.discard(event.key)
            elif event.type == pygame.MOUSEMOTION:
                if not self.captured:
                    self.mouse_position = event.pos
            elif event.type == pygame.MOUSEBUTTONDOWN:
                self.mouse_position = event.pos
                self.mouse_buttons.add(event.button)
                if event.button == 1:
                    self.mouse_press_position = event.pos
                    self.mouse_pressed.add(event.button)
                elif event.button in (4, 5):
                    self.wheel += 1 if event.button == 4 else -1
            elif event.type == pygame.MOUSEBUTTONUP:
                self.mouse_position = event.pos
                self.mouse_buttons.discard(event.button)
                if event.button == 1:
                    self.mouse_release_position = event.pos
                    self.mouse_released_buttons.add(event.button)
            elif event.type == _WINDOWFOCUSLOST:
                self.focus_lost = True
                self.keys_held.clear()
                self.mouse_buttons.clear()
            elif event.type == pygame.VIDEORESIZE:
                self.resized_to = (int(event.w), int(event.h))
            elif event.type == _WINDOWSIZECHANGED:
                width = int(getattr(event, "x", getattr(event, "w", 0)))
                height = int(getattr(event, "y", getattr(event, "h", 0)))
                if width > 0 and height > 0:
                    self.resized_to = (width, height)
        if self.captured:
            dx, dy = pygame.mouse.get_rel()
            if self._suppress_delta:
                dx, dy = (0.0, 0.0)
                self._suppress_delta = False
            self.mouse_delta = (float(dx), float(dy))
            if not self._relative_mode:
                cx, cy = (self._window_size[0] // 2, self._window_size[1] // 2)
                pygame.mouse.set_pos(cx, cy)
        else:
            self.mouse_delta = (0.0, 0.0)
            self._suppress_delta = True

    def capture_mouse(self) -> None:
        if self.captured:
            return
        pygame.mouse.get_rel()
        pygame.event.set_grab(True)
        pygame.mouse.set_visible(False)
        try:
            pygame.mouse.set_relative_mode(True)
            self._relative_mode = True
        except (AttributeError, pygame.error) as exc:
            self._relative_mode = False
            log.warning(
                "Modo relativo no disponible; se usará recentrado por frame: %s", exc
            )
        if not self._relative_mode:
            cx, cy = (self._window_size[0] // 2, self._window_size[1] // 2)
            pygame.mouse.set_pos(cx, cy)
        pygame.mouse.get_rel()
        self._suppress_delta = True
        self.captured = True
        log.info("Mouse capturado")

    def release_mouse(self) -> None:
        if not self.captured:
            return
        if self._relative_mode:
            try:
                pygame.mouse.set_relative_mode(False)
            except (AttributeError, pygame.error):
                pass
        self._relative_mode = False
        pygame.event.set_grab(False)
        pygame.mouse.set_visible(True)
        pygame.mouse.get_rel()
        self._suppress_delta = True
        self.captured = False
        self.keys_held.clear()
        self.mouse_buttons.clear()
        log.info("Mouse liberado")

    def flush_motion(self) -> None:
        pygame.mouse.get_rel()
        self._suppress_delta = True

    def was_pressed(self, key: int) -> bool:
        return key in self.keys_pressed

    def is_held(self, key: int) -> bool:
        return key in self.keys_held

    def mouse_clicked(self, button: int = 1) -> bool:
        return button in self.mouse_pressed

    def mouse_released(self, button: int = 1) -> bool:
        return button in self.mouse_released_buttons

    def mouse_is_held(self, button: int = 1) -> bool:
        return button in self.mouse_buttons

    def consume_resize(self) -> tuple[int, int] | None:
        size = self.resized_to
        self.resized_to = None
        return size
