from __future__ import annotations

from collections.abc import Sequence

import glm
import numpy as np

FLOAT = np.float32
Vec3 = np.ndarray
Mat4 = np.ndarray


def vec3(x: float, y: float, z: float) -> Vec3:
    return np.array([x, y, z], dtype=FLOAT)


def normalize(vector: Sequence[float]) -> Vec3:
    v = glm.vec3(vector[0], vector[1], vector[2])
    length = glm.length(v)
    return (
        np.zeros(3, dtype=FLOAT)
        if length <= 1e-08
        else np.array(glm.normalize(v), dtype=FLOAT)
    )


def perspective(
    fov_deg: float, aspect: float, near: float = 0.05, far: float = 250.0
) -> Mat4:
    asp = max(float(aspect), 0.0001)
    fov_rad = glm.radians(max(1.0, min(179.0, float(fov_deg))))
    return np.array(glm.perspective(fov_rad, asp, float(near), float(far)), dtype=FLOAT)


def look_at(
    eye: Sequence[float], target: Sequence[float], up: Sequence[float] = (0.0, 1.0, 0.0)
) -> Mat4:
    e = glm.vec3(float(eye[0]), float(eye[1]), float(eye[2]))
    t = glm.vec3(float(target[0]), float(target[1]), float(target[2]))
    u = glm.vec3(float(up[0]), float(up[1]), float(up[2]))
    return np.array(glm.lookAt(e, t, u), dtype=FLOAT)


def translation(position: Sequence[float]) -> Mat4:
    return np.array(
        glm.translate(
            glm.mat4(1.0),
            glm.vec3(float(position[0]), float(position[1]), float(position[2])),
        ),
        dtype=FLOAT,
    )


def scaling(scale: Sequence[float] | float) -> Mat4:
    sc = (
        (float(scale), float(scale), float(scale))
        if isinstance(scale, (int, float))
        else (float(scale[0]), float(scale[1]), float(scale[2]))
    )
    return np.array(glm.scale(glm.mat4(1.0), glm.vec3(*sc)), dtype=FLOAT)


def rotation_x(angle: float) -> Mat4:
    return np.array(
        glm.rotate(glm.mat4(1.0), float(angle), glm.vec3(1, 0, 0)), dtype=FLOAT
    )


def rotation_y(angle: float) -> Mat4:
    return np.array(
        glm.rotate(glm.mat4(1.0), float(angle), glm.vec3(0, 1, 0)), dtype=FLOAT
    )


def rotation_z(angle: float) -> Mat4:
    return np.array(
        glm.rotate(glm.mat4(1.0), float(angle), glm.vec3(0, 0, 1)), dtype=FLOAT
    )


def model_matrix(
    position: Sequence[float] = (0.0, 0.0, 0.0),
    scale: Sequence[float] | float = (1.0, 1.0, 1.0),
    rotation: Sequence[float] = (0.0, 0.0, 0.0),
) -> Mat4:
    m = glm.translate(
        glm.mat4(1.0),
        glm.vec3(float(position[0]), float(position[1]), float(position[2])),
    )
    if rotation[2]:
        m = glm.rotate(m, float(rotation[2]), glm.vec3(0, 0, 1))
    if rotation[1]:
        m = glm.rotate(m, float(rotation[1]), glm.vec3(0, 1, 0))
    if rotation[0]:
        m = glm.rotate(m, float(rotation[0]), glm.vec3(1, 0, 0))
    sc = (
        (float(scale), float(scale), float(scale))
        if isinstance(scale, (int, float))
        else (float(scale[0]), float(scale[1]), float(scale[2]))
    )
    m = glm.scale(m, glm.vec3(*sc))
    return np.array(m, dtype=FLOAT)


def facing_matrix(
    position: Sequence[float], normal: Sequence[float], scale: float = 1.0
) -> Mat4:
    n_arr = normalize(normal)
    if float(np.linalg.norm(n_arr)) <= 1e-06:
        n_arr = vec3(0.0, 0.0, 1.0)
    hint = vec3(0.0, 0.0, 1.0) if abs(float(n_arr[1])) > 0.95 else vec3(0.0, 1.0, 0.0)
    right = normalize(np.cross(hint, n_arr))
    up = normalize(np.cross(n_arr, right))
    m = np.eye(4, dtype=FLOAT)
    m[:3, 0] = right * float(scale)
    m[:3, 1] = up * float(scale)
    m[:3, 2] = n_arr
    m[:3, 3] = np.asarray(position, dtype=FLOAT)
    return m


def beam_matrix(start: Sequence[float], end: Sequence[float], thickness: float) -> Mat4:
    a = np.asarray(start, dtype=FLOAT)
    b = np.asarray(end, dtype=FLOAT)
    delta = b - a
    length = float(np.linalg.norm(delta))
    direction = vec3(0.0, 0.0, 1.0) if length <= 1e-06 else normalize(delta)
    length = max(0.0001, length)
    hint = (
        vec3(0.0, 0.0, 1.0) if abs(float(direction[1])) > 0.95 else vec3(0.0, 1.0, 0.0)
    )
    right = normalize(np.cross(hint, direction))
    up = normalize(np.cross(direction, right))
    width = max(0.0001, float(thickness))
    m = np.eye(4, dtype=FLOAT)
    m[:3, 0] = right * width
    m[:3, 1] = up * width
    m[:3, 2] = direction * length
    m[:3, 3] = (a + b) * 0.5
    return m


def normal_matrix(model: Mat4) -> np.ndarray:
    g_m4 = glm.mat4(*[glm.vec4(*row) for row in model])
    return np.array(glm.inverse(glm.mat3(g_m4)), dtype=FLOAT)


def project_point(
    point: Sequence[float], view_projection: Mat4, width: int, height: int
) -> tuple[float, float] | None:
    clip = view_projection @ np.array(
        [float(point[0]), float(point[1]), float(point[2]), 1.0], dtype=FLOAT
    )
    if clip[3] <= 1e-05:
        return None
    ndc = clip[:3] / clip[3]
    if not (-1.4 <= ndc[0] <= 1.4 and -1.4 <= ndc[1] <= 1.4):
        return None
    return (
        (float(ndc[0]) * 0.5 + 0.5) * width,
        (1.0 - (float(ndc[1]) * 0.5 + 0.5)) * height,
    )
