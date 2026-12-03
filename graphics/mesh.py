from __future__ import annotations

import ctypes
import math
from pathlib import Path

import numpy as np
from OpenGL import GL

from config.defaults import MODELS_DIR

_STRIDE = 6 * 4


class Mesh:
    def __init__(
        self,
        positions: np.ndarray,
        normals: np.ndarray,
        indices: np.ndarray | None = None,
        mode: int = GL.GL_TRIANGLES,
    ) -> None:
        positions = np.asarray(positions, dtype=np.float32).reshape(-1, 3)
        normals = np.asarray(normals, dtype=np.float32).reshape(-1, 3)
        if len(positions) != len(normals):
            raise ValueError("positions y normals deben tener el mismo tamaño")
        self.vertex_count = len(positions)
        self.index_count = 0 if indices is None else len(indices)
        self.mode = mode
        self.vao = int(GL.glGenVertexArrays(1))
        self.vbo = int(GL.glGenBuffers(1))
        self.ebo = 0
        GL.glBindVertexArray(self.vao)
        interleaved = np.hstack([positions, normals]).astype(np.float32)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        GL.glBufferData(
            GL.GL_ARRAY_BUFFER, interleaved.nbytes, interleaved, GL.GL_STATIC_DRAW
        )
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(
            0, 3, GL.GL_FLOAT, GL.GL_FALSE, _STRIDE, ctypes.c_void_p(0)
        )
        GL.glEnableVertexAttribArray(1)
        GL.glVertexAttribPointer(
            1, 3, GL.GL_FLOAT, GL.GL_FALSE, _STRIDE, ctypes.c_void_p(12)
        )
        if indices is not None:
            index_data = np.asarray(indices, dtype=np.uint32)
            self.ebo = int(GL.glGenBuffers(1))
            GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
            GL.glBufferData(
                GL.GL_ELEMENT_ARRAY_BUFFER,
                index_data.nbytes,
                index_data,
                GL.GL_STATIC_DRAW,
            )
        GL.glBindVertexArray(0)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)

    def draw(self) -> None:
        GL.glBindVertexArray(self.vao)
        if self.index_count:
            GL.glDrawElements(self.mode, self.index_count, GL.GL_UNSIGNED_INT, None)
        else:
            GL.glDrawArrays(self.mode, 0, self.vertex_count)

    def dispose(self) -> None:
        if self.ebo:
            GL.glDeleteBuffers(1, [self.ebo])
            self.ebo = 0
        if self.vbo:
            GL.glDeleteBuffers(1, [self.vbo])
            self.vbo = 0
        if self.vao:
            GL.glDeleteVertexArrays(1, [self.vao])
            self.vao = 0


def load_obj(path: Path | str) -> Mesh:
    positions: list[float] = []
    normals: list[float] = []
    v_pool: list[list[float]] = []
    vn_pool: list[list[float]] = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("v "):
                v_pool.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vn "):
                vn_pool.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                for token in line.split()[1:]:
                    parts = token.split("/")
                    v_idx = int(parts[0]) - 1
                    vn_idx = int(parts[2]) - 1 if len(parts) > 2 and parts[2] else 0
                    positions.extend(v_pool[v_idx])
                    normals.extend(vn_pool[vn_idx] if vn_pool else [0.0, 1.0, 0.0])
    pos_arr = np.array(positions, dtype=np.float32).reshape(-1, 3)
    norm_arr = np.array(normals, dtype=np.float32).reshape(-1, 3)
    return Mesh(pos_arr, norm_arr, None, GL.GL_TRIANGLES)


def cube(size: float = 1.0) -> Mesh:
    return load_obj(MODELS_DIR / "cube.obj")


def room(
    width: float = 24.0,
    height: float = 8.0,
    depth: float = 28.0,
    center_z: float = -6.0,
) -> Mesh:
    return load_obj(MODELS_DIR / "room.obj")


def quad_xz(size_x: float = 1.0, size_z: float = 1.0) -> Mesh:
    return load_obj(MODELS_DIR / "quad_xz.obj")


def uv_sphere(radius: float = 1.0, segments: int = 32, rings: int = 20) -> Mesh:
    return load_obj(MODELS_DIR / "sphere.obj")


def disc(radius: float = 1.0, segments: int = 64) -> Mesh:
    return load_obj(MODELS_DIR / "disc.obj")


def grid_lines(
    x_min: float, x_max: float, z_min: float, z_max: float, step: float, y: float = 0.02
) -> Mesh:
    positions: list[float] = []
    x = x_min
    while x <= x_max + 1e-06:
        positions.extend([x, y, z_min, x, y, z_max])
        x += step
    z = z_min
    while z <= z_max + 1e-06:
        positions.extend([x_min, y, z, x_max, y, z])
        z += step
    count = len(positions) // 3
    normals = [0.0, 1.0, 0.0] * count
    return Mesh(
        np.array(positions, dtype=np.float32),
        np.array(normals, dtype=np.float32),
        None,
        GL.GL_LINES,
    )


def ring_lines(radius: float = 1.0, segments: int = 96, y: float = 0.03) -> Mesh:
    positions: list[float] = []
    for i in range(segments):
        a0 = math.tau * i / segments
        a1 = math.tau * (i + 1) / segments
        positions.extend(
            [
                math.cos(a0) * radius,
                y,
                math.sin(a0) * radius,
                math.cos(a1) * radius,
                y,
                math.sin(a1) * radius,
            ]
        )
    count = len(positions) // 3
    normals = [0.0, 1.0, 0.0] * count
    return Mesh(
        np.array(positions, dtype=np.float32),
        np.array(normals, dtype=np.float32),
        None,
        GL.GL_LINES,
    )
