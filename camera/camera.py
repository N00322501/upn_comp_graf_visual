from __future__ import annotations

import math

import numpy as np

from camera import math3d
from config.defaults import (
    MOUSE_DEG_PER_PIXEL,
    PITCH_LIMIT_DEG,
    PLAYER_EYE,
    PLAYER_STRAFE_ACCEL,
    PLAYER_STRAFE_DECEL,
    PLAYER_STRAFE_LIMIT,
    PLAYER_STRAFE_SPEED,
)

_PITCH_LIMIT = math.radians(PITCH_LIMIT_DEG)


class FPSCamera:
    def __init__(
        self,
        position: tuple[float, float, float] = PLAYER_EYE,
        yaw: float = 0.0,
        pitch: float = 0.0,
        fov: float = 90.0,
    ) -> None:
        self.position = np.array(position, dtype=np.float32)
        self.yaw = float(yaw)
        self.pitch = float(pitch)
        self.fov = float(fov)
        self.strafe_velocity = 0.0
        self._shake_intensity = 0.0
        self._shake_duration = 0.0
        self._shake_age = 0.0
        self._shake_phase = 0.0
        self._view = math3d.look_at(
            self.position, self.position + self.forward, (0.0, 1.0, 0.0)
        )

    @property
    def forward(self) -> np.ndarray:
        cos_pitch = math.cos(self.pitch)
        return math3d.vec3(
            math.sin(self.yaw) * cos_pitch,
            math.sin(self.pitch),
            -math.cos(self.yaw) * cos_pitch,
        )

    @property
    def right(self) -> np.ndarray:
        return math3d.vec3(math.cos(self.yaw), 0.0, math.sin(self.yaw))

    @property
    def up(self) -> np.ndarray:
        return math3d.normalize(np.cross(self.right, self.forward))

    def reset(self) -> None:
        self.position = np.array(PLAYER_EYE, dtype=np.float32)
        self.yaw = 0.0
        self.pitch = 0.0
        self.strafe_velocity = 0.0
        self._shake_intensity = 0.0
        self._shake_duration = 0.0
        self._shake_age = 0.0
        self._refresh_view()

    def stop_motion(self) -> None:
        self.strafe_velocity = 0.0
        self._shake_intensity = 0.0
        self._refresh_view()

    @property
    def shake_amount(self) -> float:
        if self._shake_intensity <= 0.0 or self._shake_duration <= 1e-05:
            return 0.0
        t = max(0.0, min(1.0, self._shake_age / self._shake_duration))
        return self._shake_intensity * ((1.0 - t) ** 2.2)

    def add_shake(self, intensity: float = 1.0, duration: float = 0.34) -> None:
        strength = max(0.0, min(1.6, float(intensity)))
        if strength <= 0.0:
            return
        self._shake_intensity = max(self.shake_amount, strength)
        self._shake_duration = max(0.08, float(duration))
        self._shake_age = 0.0
        self._refresh_view()

    def update_shake(self, dt: float) -> None:
        if self._shake_intensity <= 0.0:
            return
        step = max(0.0, float(dt))
        self._shake_age += step
        self._shake_phase += step
        if self._shake_age >= self._shake_duration:
            self._shake_intensity = 0.0
            self._shake_age = 0.0
        self._refresh_view()

    def strafe(self, direction: float, dt: float) -> None:
        step = max(0.0, float(dt))
        if step <= 0.0:
            return
        axis = max(-1.0, min(1.0, float(direction)))
        target_speed = axis * PLAYER_STRAFE_SPEED
        if abs(axis) > 1e-04:
            # Extra responsiveness when counter-strafing in the opposite direction
            rate = (
                PLAYER_STRAFE_ACCEL + PLAYER_STRAFE_DECEL
                if self.strafe_velocity * target_speed < 0.0
                else PLAYER_STRAFE_ACCEL
            )
        else:
            rate = PLAYER_STRAFE_DECEL
        delta = target_speed - self.strafe_velocity
        max_change = rate * step
        if abs(delta) <= max_change:
            self.strafe_velocity = target_speed
        else:
            self.strafe_velocity += math.copysign(max_change, delta)
        if abs(self.strafe_velocity) <= 1e-05 and abs(axis) <= 1e-04:
            self.strafe_velocity = 0.0
            return
        new_x = float(self.position[0]) + self.strafe_velocity * step
        limit = float(PLAYER_STRAFE_LIMIT)
        if new_x <= -limit:
            new_x = -limit
            if self.strafe_velocity < 0.0:
                self.strafe_velocity = 0.0
        elif new_x >= limit:
            new_x = limit
            if self.strafe_velocity > 0.0:
                self.strafe_velocity = 0.0
        self.position[0] = np.float32(new_x)
        self.position[1] = np.float32(PLAYER_EYE[1])
        self.position[2] = np.float32(PLAYER_EYE[2])
        self._refresh_view()

    def _refresh_view(self) -> None:
        amp = self.shake_amount
        if amp <= 1e-05:
            self._view = math3d.look_at(
                self.position, self.position + self.forward, (0.0, 1.0, 0.0)
            )
            return
        p = self._shake_phase
        ox = (math.sin(p * 41.0) * 0.65 + math.cos(p * 67.0) * 0.35) * 0.048 * amp
        oy = (math.cos(p * 47.0) * 0.6 + math.sin(p * 73.0) * 0.4) * 0.042 * amp
        dyaw = math.sin(p * 37.0) * math.radians(0.46) * amp
        dpitch = math.cos(p * 53.0) * math.radians(0.42) * amp
        roll = math.sin(p * 43.0) * math.radians(0.62) * amp
        rgt = self.right
        upv = self.up
        eye = self.position + rgt * ox + upv * oy
        shaken_pitch = max(-_PITCH_LIMIT, min(_PITCH_LIMIT, self.pitch + dpitch))
        shaken_yaw = self.yaw + dyaw
        cos_p = math.cos(shaken_pitch)
        fwd = math3d.vec3(
            math.sin(shaken_yaw) * cos_p,
            math.sin(shaken_pitch),
            -math.cos(shaken_yaw) * cos_p,
        )
        world_up = (
            math.sin(roll) * float(rgt[0]),
            math.cos(roll),
            math.sin(roll) * float(rgt[2]),
        )
        self._view = math3d.look_at(eye, eye + fwd, world_up)

    def look(
        self, dx: float, dy: float, sensitivity: float, invert_y: bool = False
    ) -> None:
        radians_per_pixel = math.radians(MOUSE_DEG_PER_PIXEL * max(0.01, sensitivity))
        self.yaw += dx * radians_per_pixel
        self.pitch += (-dy if not invert_y else dy) * radians_per_pixel
        self.pitch = max(-_PITCH_LIMIT, min(_PITCH_LIMIT, self.pitch))
        self.yaw = (self.yaw + math.pi) % math.tau - math.pi
        self._refresh_view()

    def set_angles(self, yaw: float, pitch: float) -> None:
        self.yaw = (float(yaw) + math.pi) % math.tau - math.pi
        self.pitch = max(-_PITCH_LIMIT, min(_PITCH_LIMIT, float(pitch)))
        self._refresh_view()

    def view_projection(self, width: int, height: int) -> np.ndarray:
        aspect = width / max(1, height)
        projection = math3d.perspective(self.fov, aspect)
        return (projection @ self._view).astype(np.float32)

    def project(self, point: tuple[float, float, float], width: int, height: int):
        return math3d.project_point(
            point, self.view_projection(width, height), width, height
        )
