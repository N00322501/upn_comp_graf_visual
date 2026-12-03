from __future__ import annotations

import ctypes
import sys
from collections import OrderedDict
from pathlib import Path

import numpy as np
import pygame
from OpenGL import GL

from graphics.shader import ShaderProgram, load_program

_FONT_STACK = "segoeui,segoe ui,arial,helvetica,sans-serif,bahnschrift"
_TEXTURE_LIMIT = 256


class Texture:
    def __init__(self, handle: int, width: int, height: int) -> None:
        self.handle = int(handle)
        self.width = int(width)
        self.height = int(height)

    def bind(self) -> None:
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.handle)

    def dispose(self) -> None:
        if self.handle:
            GL.glDeleteTextures([self.handle])
            self.handle = 0


def _new_texture(width: int, height: int, data: bytes | np.ndarray) -> Texture:
    handle = int(GL.glGenTextures(1))
    GL.glBindTexture(GL.GL_TEXTURE_2D, handle)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)
    GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
    GL.glTexImage2D(
        GL.GL_TEXTURE_2D,
        0,
        GL.GL_RGBA8,
        width,
        height,
        0,
        GL.GL_RGBA,
        GL.GL_UNSIGNED_BYTE,
        data,
    )
    GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 4)
    GL.glBindTexture(GL.GL_TEXTURE_2D, 0)
    return Texture(handle, width, height)


def solid_white() -> Texture:
    return _new_texture(1, 1, np.array([[[255, 255, 255, 255]]], dtype=np.uint8))


def from_surface(surface: pygame.Surface) -> Texture:
    if surface.get_width() <= 0 or surface.get_height() <= 0:
        raise ValueError("superficie vacía")
    converter = getattr(pygame.image, "tobytes", None) or pygame.image.tostring
    data = converter(surface, "RGBA", False)
    return _new_texture(surface.get_width(), surface.get_height(), data)


def radial_glow(size: int = 128, exponent: float = 2.2) -> Texture:
    size = max(8, int(size))
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    x, y = np.meshgrid(coords, coords)
    radius = np.clip(np.sqrt(x * x + y * y), 0.0, 1.0)
    alpha = np.power(1.0 - radius, exponent)
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0:3] = 255
    rgba[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return _new_texture(size, size, rgba)


sys.modules.setdefault("graphics.textures", sys.modules[__name__])
_FONT_STACK = "segoeui,segoe ui,arial,helvetica,sans-serif,bahnschrift"
_TEXTURE_LIMIT = 256


class UIRenderer:
    def __init__(self, shader_dir: Path, width: int, height: int) -> None:
        self.program: ShaderProgram = load_program(shader_dir, "ui")
        self.white = solid_white()
        self._textures: OrderedDict[tuple[str, int, bool], Texture] = OrderedDict()
        self._image_textures: dict[str, Texture] = {}
        self._fonts: dict[tuple[int, bool], pygame.font.Font] = {}
        self.width = int(width)
        self.height = int(height)
        self._bound_texture = 0
        self.vao = int(GL.glGenVertexArrays(1))
        self.vbo = int(GL.glGenBuffers(1))
        quad = [
            (0.0, 0.0, 0.0, 0.0),
            (1.0, 0.0, 1.0, 0.0),
            (0.0, 1.0, 0.0, 1.0),
            (1.0, 1.0, 1.0, 1.0),
        ]
        data = np.array(quad, dtype=np.float32)
        GL.glBindVertexArray(self.vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, data.nbytes, data, GL.GL_STATIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 16, ctypes.c_void_p(0))
        GL.glEnableVertexAttribArray(1)
        GL.glVertexAttribPointer(1, 2, GL.GL_FLOAT, GL.GL_FALSE, 16, ctypes.c_void_p(8))
        GL.glBindVertexArray(0)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        self.program.use()
        self.program.set_int("u_texture", 0)
        GL.glUseProgram(0)

    def begin(self, width: int, height: int) -> None:
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        self.program.use()
        self.program.set_vec2("u_window", self.width, self.height)
        self.program.set_vec4("u_uv_rect", 0.0, 0.0, 1.0, 1.0)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindVertexArray(self.vao)
        self._bound_texture = 0

    def end(self) -> None:
        GL.glBindVertexArray(0)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_CULL_FACE)
        GL.glBindTexture(GL.GL_TEXTURE_2D, 0)
        self._bound_texture = 0
        GL.glUseProgram(0)

    def dispose(self) -> None:
        for texture in self._textures.values():
            texture.dispose()
        self._textures.clear()
        for texture in self._image_textures.values():
            texture.dispose()
        self._image_textures.clear()
        self._fonts.clear()
        if self.white:
            self.white.dispose()
            self.white = None
        if self.vbo:
            GL.glDeleteBuffers(1, [self.vbo])
            self.vbo = 0
        if self.vao:
            GL.glDeleteVertexArrays(1, [self.vao])
            self.vao = 0
        self.program.dispose()

    def draw_rect(
        self, x: float, y: float, width: float, height: float, color, alpha: float = 1.0
    ) -> None:
        if width <= 0 or height <= 0 or alpha <= 0:
            return
        self._draw_texture(self.white, x, y, width, height, color, alpha)

    def draw_rect_outline(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        color,
        thickness: float = 1.0,
        alpha: float = 1.0,
    ) -> None:
        t = max(1.0, float(thickness))
        self.draw_rect(x, y, width, t, color, alpha)
        self.draw_rect(x, y + height - t, width, t, color, alpha)
        self.draw_rect(x, y, t, height, color, alpha)
        self.draw_rect(x + width - t, y, t, height, color, alpha)

    def draw_line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color,
        thickness: float = 1.0,
        alpha: float = 1.0,
    ) -> None:
        if abs(y2 - y1) <= abs(x2 - x1):
            self.draw_rect(
                min(x1, x2),
                y1 - thickness / 2,
                abs(x2 - x1) + thickness,
                thickness,
                color,
                alpha,
            )
        else:
            self.draw_rect(
                x1 - thickness / 2,
                min(y1, y2),
                thickness,
                abs(y2 - y1) + thickness,
                color,
                alpha,
            )

    def measure_text(self, text: str, size: int, bold: bool = False) -> tuple[int, int]:
        font = self._font(size, bold)
        return font.size(text)

    def draw_text(
        self,
        text: str,
        x: float,
        y: float,
        size: int,
        color,
        alpha: float = 1.0,
        bold: bool = False,
        align: str = "left",
    ) -> int:
        if not text:
            return 0
        size = max(1, int(size))
        font = self._font(size, bold)
        texture = self._text_texture(text, size, bold, font)
        width, height = (texture.width, texture.height)
        draw_x = float(x)
        if align == "center":
            draw_x -= width / 2
        elif align == "right":
            draw_x -= width
        self._draw_texture(texture, draw_x, y, width, height, color, alpha)
        return width

    def draw_image(
        self,
        path: Path | str,
        x: float,
        y: float,
        width: float,
        height: float,
        color=(255, 255, 255),
        alpha: float = 1.0,
    ) -> None:
        if width <= 0 or height <= 0 or alpha <= 0:
            return
        key = str(path)
        texture = self._image_textures.get(key)
        if texture is None:
            p = Path(path)
            if not p.is_file():
                return
            surf = pygame.image.load(str(p)).convert_alpha()
            texture = from_surface(surf)
            self._image_textures[key] = texture
        self._draw_texture(texture, x, y, width, height, color, alpha)

    def _font(self, size: int, bold: bool) -> pygame.font.Font:
        key = (int(size), bool(bold))
        font = self._fonts.get(key)
        if font is None:
            font = pygame.font.SysFont(_FONT_STACK, int(size), bold=bold)
            self._fonts[key] = font
        return font

    def _text_texture(
        self, text: str, size: int, bold: bool, font: pygame.font.Font
    ) -> Texture:
        key = (text, size, bold)
        cached = self._textures.get(key)
        if cached is not None:
            self._textures.move_to_end(key)
            return cached
        surface = font.render(text, True, (255, 255, 255))
        texture = from_surface(surface)
        self._textures[key] = texture
        while len(self._textures) > _TEXTURE_LIMIT:
            _, evicted = self._textures.popitem(last=False)
            if evicted.handle == self._bound_texture:
                self._bound_texture = 0
            evicted.dispose()
        return texture

    def _draw_texture(
        self,
        texture: Texture,
        x: float,
        y: float,
        width: float,
        height: float,
        color,
        alpha: float,
    ) -> None:
        self.program.set_vec4("u_rect", float(x), float(y), float(width), float(height))
        self.program.set_vec4(
            "u_color",
            color[0] / 255.0,
            color[1] / 255.0,
            color[2] / 255.0,
            float(alpha),
        )
        if texture.handle != self._bound_texture:
            GL.glBindTexture(GL.GL_TEXTURE_2D, texture.handle)
            self._bound_texture = texture.handle
        GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
