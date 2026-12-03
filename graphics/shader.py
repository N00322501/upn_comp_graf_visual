from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from OpenGL import GL

log = logging.getLogger(__name__)


class ShaderError(RuntimeError):
    pass


class ShaderProgram:
    def __init__(self, vertex_path: Path, fragment_path: Path) -> None:
        self.vertex_path = Path(vertex_path)
        self.fragment_path = Path(fragment_path)
        self.program = 0
        self._uniforms: dict[str, int] = {}
        vertex = self._compile(GL.GL_VERTEX_SHADER, self.vertex_path)
        try:
            fragment = self._compile(GL.GL_FRAGMENT_SHADER, self.fragment_path)
        except ShaderError:
            GL.glDeleteShader(vertex)
            raise
        try:
            self.program = GL.glCreateProgram()
            GL.glAttachShader(self.program, vertex)
            GL.glAttachShader(self.program, fragment)
            GL.glLinkProgram(self.program)
            if not GL.glGetProgramiv(self.program, GL.GL_LINK_STATUS):
                log_text = _log_text(GL.glGetProgramInfoLog(self.program))
                raise ShaderError(
                    f"Fallo al enlazar {self.vertex_path.name}: {log_text}"
                )
        except ShaderError:
            self.dispose()
            raise
        finally:
            GL.glDeleteShader(vertex)
            GL.glDeleteShader(fragment)
        log.info(
            "Shader enlazado: %s + %s", self.vertex_path.name, self.fragment_path.name
        )

    def _compile(self, stage: int, path: Path) -> int:
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ShaderError(f"No se pudo leer el shader {path}: {exc}") from exc
        shader = GL.glCreateShader(stage)
        GL.glShaderSource(shader, source)
        GL.glCompileShader(shader)
        if not GL.glGetShaderiv(shader, GL.GL_COMPILE_STATUS):
            log_text = _log_text(GL.glGetShaderInfoLog(shader))
            GL.glDeleteShader(shader)
            raise ShaderError(f"Fallo al compilar {path.name}: {log_text}")
        return shader

    def use(self) -> None:
        GL.glUseProgram(self.program)

    def _location(self, name: str) -> int:
        if name not in self._uniforms:
            self._uniforms[name] = int(GL.glGetUniformLocation(self.program, name))
        return self._uniforms[name]

    def set_int(self, name: str, value: int) -> None:
        location = self._location(name)
        if location >= 0:
            GL.glUniform1i(location, int(value))

    def set_float(self, name: str, value: float) -> None:
        location = self._location(name)
        if location >= 0:
            GL.glUniform1f(location, float(value))

    def set_vec2(self, name: str, x: float, y: float) -> None:
        location = self._location(name)
        if location >= 0:
            GL.glUniform2f(location, float(x), float(y))

    def set_vec3(self, name: str, x: float, y: float, z: float) -> None:
        location = self._location(name)
        if location >= 0:
            GL.glUniform3f(location, float(x), float(y), float(z))

    def set_vec3v(self, name: str, value) -> None:
        location = self._location(name)
        if location >= 0:
            GL.glUniform3f(location, float(value[0]), float(value[1]), float(value[2]))

    def set_vec4(self, name: str, r: float, g: float, b: float, a: float) -> None:
        location = self._location(name)
        if location >= 0:
            GL.glUniform4f(location, float(r), float(g), float(b), float(a))

    def set_mat4(self, name: str, matrix: np.ndarray) -> None:
        location = self._location(name)
        if location >= 0:
            data = np.ascontiguousarray(np.asarray(matrix, dtype=np.float32).T)
            GL.glUniformMatrix4fv(location, 1, GL.GL_FALSE, data)

    def set_mat3(self, name: str, matrix: np.ndarray) -> None:
        location = self._location(name)
        if location >= 0:
            data = np.ascontiguousarray(np.asarray(matrix, dtype=np.float32).T)
            GL.glUniformMatrix3fv(location, 1, GL.GL_FALSE, data)

    def dispose(self) -> None:
        if self.program:
            GL.glDeleteProgram(self.program)
            self.program = 0
            self._uniforms.clear()


def _log_text(raw) -> str:
    if raw is None:
        return "sin log"
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace").strip() or "sin log"
    return str(raw).strip() or "sin log"


def load_program(
    shader_dir: Path,
    stem: str,
    *,
    vertex_suffix: str = ".vert",
    fragment_suffix: str = ".frag",
) -> ShaderProgram:
    return ShaderProgram(
        Path(shader_dir) / f"{stem}{vertex_suffix}",
        Path(shader_dir) / f"{stem}{fragment_suffix}",
    )
