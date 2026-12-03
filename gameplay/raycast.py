from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RayHit:
    target: object
    distance: float
    point: np.ndarray
    normal: np.ndarray

def normalize_direction(direction: Sequence[float]) -> np.ndarray | None:
    value = np.asarray(direction, dtype=np.float64).reshape(3)
    length = float(np.linalg.norm(value))
    if length <= 1e-08:
        return None
    return value / length

def ray_sphere(origin: Sequence[float], direction: Sequence[float], center: Sequence[float], radius: float) -> float | None:
    radius = float(radius)
    if radius <= 0.0:
        return None
    origin_v = np.asarray(origin, dtype=np.float64).reshape(3)
    direction_v = np.asarray(direction, dtype=np.float64).reshape(3)
    center_v = np.asarray(center, dtype=np.float64).reshape(3)
    oc = origin_v - center_v
    b = float(np.dot(oc, direction_v))
    c = float(np.dot(oc, oc)) - radius * radius
    discriminant = b * b - c
    if discriminant < 0.0:
        return None
    root = math.sqrt(discriminant)
    near = -b - root
    far = -b + root
    if near > 0.0001:
        return near
    if far > 0.0001:
        return far
    return None

def pick_target(origin: Sequence[float], direction: Sequence[float], candidates: Iterable[object], max_range: float) -> RayHit | None:
    direction_v = normalize_direction(direction)
    if direction_v is None:
        return None
    origin_v = np.asarray(origin, dtype=np.float64).reshape(3)
    limit = max(0.0, float(max_range))
    best: RayHit | None = None
    for candidate in candidates:
        if not bool(getattr(candidate, 'collidable', True)):
            continue
        radius = float(getattr(candidate, 'collision_radius', 0.0))
        center = np.asarray(getattr(candidate, 'position', ()), dtype=np.float64).reshape(3)
        distance = ray_sphere(origin_v, direction_v, center, radius)
        if distance is None or distance > limit:
            continue
        if best is not None and distance >= best.distance:
            continue
        point = origin_v + direction_v * distance
        normal = point - center
        normal_length = float(np.linalg.norm(normal))
        if normal_length <= 1e-08:
            normal = -direction_v
        else:
            normal = normal / normal_length
        best = RayHit(target=candidate, distance=float(distance), point=point.astype(np.float32), normal=normal.astype(np.float32))
    return best
