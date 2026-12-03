from __future__ import annotations

import logging
from dataclasses import dataclass

import pygame
from OpenGL import GL

from config.defaults import WINDOW_CAPTION, WindowSettings

log = logging.getLogger(__name__)


class GraphicsError(RuntimeError):
    pass


@dataclass
class GLInfo:
    version: str = ""
    vendor: str = ""
    renderer: str = ""
    shading_language: str = ""
    samples: int = 0
    vsync: bool = False
    width: int = 0
    height: int = 0


def _gl_string(name: int) -> str:
    raw = GL.glGetString(name)
    if not raw:
        return "desconocido"
    return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)


def drain_gl_errors(where: str) -> list[int]:
    errors: list[int] = []
    for _ in range(16):
        code = int(GL.glGetError())
        if code == GL.GL_NO_ERROR:
            break
        errors.append(code)
        log.warning("OpenGL error 0x%04X en %s", code, where)
    return errors


class GraphicsContext:
    def __init__(self) -> None:
        self.surface: pygame.Surface | None = None
        self.width = 0
        self.height = 0
        self.fullscreen = False
        self.windowed_size = (0, 0)
        self.samples = 0
        self.vsync_active = False
        self.info = GLInfo()
        self._requested: tuple[int, int, bool, bool] | None = None

    @property
    def aspect(self) -> float:
        return self.width / max(1, self.height)

    @property
    def requested(self) -> tuple[int, int, bool, bool] | None:
        return self._requested

    def create(self, window: WindowSettings) -> None:
        if not pygame.get_init():
            raise GraphicsError("pygame.init() no se ha ejecutado")
        if not pygame.display.get_init():
            pygame.display.init()
        requested_vsync = bool(window.vsync)
        samples = 4
        last_error: Exception | None = None
        created = False
        attempts: list[tuple[bool, int]] = [
            (requested_vsync, samples),
            (False, samples),
            (False, 0),
        ]
        for attempt_vsync, attempt_samples in attempts:
            try:
                self._apply_attributes(attempt_samples)
                self._set_display(window, attempt_vsync)
                self.samples = attempt_samples
                self.vsync_active = attempt_vsync
                created = True
                break
            except pygame.error as exc:
                last_error = exc
                log.warning(
                    "No se pudo crear la ventana (vsync=%s, msaa=%s): %s",
                    attempt_vsync,
                    attempt_samples,
                    exc,
                )
        if not created or pygame.display.get_surface() is None:
            raise GraphicsError(f"No se pudo crear el contexto OpenGL: {last_error}")
        self.surface = pygame.display.get_surface()
        pygame.display.set_caption(WINDOW_CAPTION)
        assert self.surface is not None
        self.width, self.height = self.surface.get_size()
        self.fullscreen = bool(window.fullscreen)
        self.windowed_size = (int(window.width), int(window.height))
        if self.samples:
            try:
                self.samples = max(0, int(GL.glGetIntegerv(GL.GL_SAMPLES)))
            except Exception:
                log.warning(
                    "No se pudo consultar GL_SAMPLES; se mantiene %d", self.samples
                )
        self._requested = (
            window.width,
            window.height,
            self.fullscreen,
            self.vsync_active,
        )
        version = _gl_string(GL.GL_VERSION)
        major, minor = self._parse_version(version)
        if (major, minor) < (3, 3):
            pygame.display.quit()
            raise GraphicsError(
                f"Se requiere OpenGL 3.3 Core y el driver ofrece {version!r}. Actualice el controlador de la GPU."
            )
        GL.glViewport(0, 0, self.width, self.height)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glEnable(GL.GL_CULL_FACE)
        GL.glCullFace(GL.GL_BACK)
        GL.glFrontFace(GL.GL_CCW)
        if self.samples:
            GL.glEnable(GL.GL_MULTISAMPLE)
        GL.glClearColor(0.015, 0.024, 0.045, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        self.info = GLInfo(
            version=version,
            vendor=_gl_string(GL.GL_VENDOR),
            renderer=_gl_string(GL.GL_RENDERER),
            shading_language=_gl_string(GL.GL_SHADING_LANGUAGE_VERSION),
            samples=self.samples,
            vsync=self.vsync_active,
            width=self.width,
            height=self.height,
        )
        log.info("OpenGL %s | %s | %s", version, self.info.vendor, self.info.renderer)
        log.info(
            "Ventana %dx%d | fullscreen=%s | vsync=%s | msaa=%dx",
            self.width,
            self.height,
            self.fullscreen,
            self.vsync_active,
            self.samples,
        )
        drain_gl_errors("inicialización del contexto")

    def _apply_attributes(self, samples: int) -> None:
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE
        )
        pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE, 24)
        pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
        pygame.display.gl_set_attribute(
            pygame.GL_MULTISAMPLEBUFFERS, 1 if samples else 0
        )
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, max(0, samples))

    def _set_display(self, window: WindowSettings, vsync: bool) -> None:
        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if window.fullscreen:
            desktop = pygame.display.get_desktop_sizes()
            size = desktop[0] if desktop else (window.width, window.height)
            flags |= pygame.FULLSCREEN
        else:
            size = (int(window.width), int(window.height))
            if window.resizable:
                flags |= pygame.RESIZABLE
        pygame.display.set_mode(size, flags, vsync=1 if vsync else 0)

    @staticmethod
    def _parse_version(version: str) -> tuple[int, int]:
        head = version.strip().split(" ")[0]
        parts = head.split(".")
        try:
            return (int(parts[0]), int(parts[1]))
        except (IndexError, ValueError):
            return (0, 0)

    def recreate(self, window: WindowSettings) -> None:
        self.create(window)

    def close(self) -> None:
        self.surface = None
        try:
            pygame.display.quit()
        except pygame.error:
            pass
