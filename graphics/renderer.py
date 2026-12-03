from __future__ import annotations

import ctypes
import math
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from OpenGL import GL

from camera import math3d
from camera.camera import FPSCamera
from graphics.mesh import (
    Mesh,
    cube,
    disc,
    grid_lines,
    quad_xz,
    ring_lines,
    room,
    uv_sphere,
)
from graphics.shader import load_program
from graphics.ui_renderer import Texture, radial_glow

if TYPE_CHECKING:
    from entities.target import Target
    from gameplay.effects import Effects
CYAN = (0.14, 0.9, 1.0)
MAGENTA = (1.0, 0.23, 0.83)
VIOLET = (0.55, 0.36, 1.0)
WHITE = (0.86, 0.96, 1.0)
METAL = (0.045, 0.065, 0.105)
PANEL_DARK = (0.018, 0.03, 0.055)
ROOM_COLOR = (0.035, 0.05, 0.08)
FLOOR_COLOR = (0.012, 0.022, 0.04)
_BASE_NEON = (
    ((-11.85, 0.05, -6.0), (0.1, 0.08, 27.6), CYAN, 1.3),
    ((11.85, 0.05, -6.0), (0.1, 0.08, 27.6), CYAN, 1.3),
    ((0.0, 0.05, -19.85), (23.6, 0.08, 0.1), VIOLET, 1.1),
    ((0.0, 0.05, 7.85), (23.6, 0.08, 0.1), MAGENTA, 0.9),
)
_GATE_BARS = (
    (-7.4, 3.0, 0.1, 4.7, CYAN, 1.6),
    (7.4, 3.0, 0.1, 4.7, CYAN, 1.6),
    (0.0, 5.3, 14.9, 0.1, CYAN, 1.7),
    (0.0, 0.7, 14.9, 0.1, MAGENTA, 1.3),
    (-5.2, 3.0, 0.04, 3.7, VIOLET, 0.85),
    (5.2, 3.0, 0.04, 3.7, VIOLET, 0.85),
)
_ORBS = (
    (-9.1, 5.9, -18.4, CYAN, 0.28),
    (9.1, 5.9, -18.4, VIOLET, 0.24),
    (0.0, 6.6, -19.1, MAGENTA, 0.2),
)


class SceneRenderer:
    def __init__(self, shader_dir: Path) -> None:
        self.mesh_shader = load_program(shader_dir, "mesh")
        self.billboard_shader = load_program(shader_dir, "billboard")
        self.room_mesh = room()
        self.floor_mesh = quad_xz()
        self.cube_mesh = cube()
        self.sphere_mesh = uv_sphere()
        self.disc_mesh = disc()
        self.grid_mesh = grid_lines(-12.0, 12.0, -20.0, 8.0, 1.0, y=0.022)
        self.ring_mesh = ring_lines(2.4, 128, y=0.035)
        self.ring_inner_mesh = ring_lines(1.15, 96, y=0.037)
        self.glow_texture: Texture = radial_glow(128)
        self.billboard_vao = int(GL.glGenVertexArrays(1))
        self.billboard_vbo = int(GL.glGenBuffers(1))
        corners = np.array(
            [[-0.5, -0.5], [0.5, -0.5], [-0.5, 0.5], [0.5, 0.5]], dtype=np.float32
        )
        GL.glBindVertexArray(self.billboard_vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.billboard_vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, corners.nbytes, corners, GL.GL_STATIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 8, ctypes.c_void_p(0))
        GL.glBindVertexArray(0)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        self._view_proj = np.eye(4, dtype=np.float32)
        self._camera_pos = np.zeros(3, dtype=np.float32)

    def dispose(self) -> None:
        for mesh in (
            self.room_mesh,
            self.floor_mesh,
            self.cube_mesh,
            self.sphere_mesh,
            self.disc_mesh,
            self.grid_mesh,
            self.ring_mesh,
            self.ring_inner_mesh,
        ):
            mesh.dispose()
        if self.billboard_vbo:
            GL.glDeleteBuffers(1, [self.billboard_vbo])
            self.billboard_vbo = 0
        if self.billboard_vao:
            GL.glDeleteVertexArrays(1, [self.billboard_vao])
            self.billboard_vao = 0
        if self.glow_texture is not None:
            self.glow_texture.dispose()
            self.glow_texture = None
        self.mesh_shader.dispose()
        self.billboard_shader.dispose()

    def begin_frame(self, width: int, height: int) -> None:
        GL.glViewport(0, 0, width, height)
        GL.glClearColor(0.01, 0.016, 0.032, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glEnable(GL.GL_CULL_FACE)
        GL.glCullFace(GL.GL_BACK)
        GL.glFrontFace(GL.GL_CCW)
        GL.glDisable(GL.GL_BLEND)

    def render(
        self,
        camera: FPSCamera,
        time: float,
        width: int,
        height: int,
        targets: tuple[Target, ...] | list[Target] = (),
        effects: Effects | None = None,
    ) -> None:
        self._view_proj = camera.view_projection(width, height)
        self._camera_pos = camera.position
        self._axes_right = camera.right
        self._axes_up = camera.up
        self.mesh_shader.use()
        self.mesh_shader.set_mat4("u_view_proj", self._view_proj)
        self.mesh_shader.set_vec3v("u_camera_pos", self._camera_pos)
        self.mesh_shader.set_float("u_fog_density", 0.02)
        self._draw_room(time)
        self._draw_decor(time)
        self._draw_targets(targets, time)
        self._draw_glows(time, targets, effects)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_CULL_FACE)
        GL.glUseProgram(0)

    def _draw(
        self,
        mesh: Mesh,
        position,
        scale,
        color,
        emissive=0.0,
        rotation=(0.0, 0.0, 0.0),
        unlit=False,
        alpha=1.0,
    ) -> None:
        self._draw_model(
            mesh,
            math3d.model_matrix(position, scale, rotation),
            color,
            emissive,
            unlit,
            alpha,
        )

    def _draw_model(
        self, mesh: Mesh, model, color, emissive=0.0, unlit=False, alpha=1.0
    ) -> None:
        self.mesh_shader.set_mat4("u_model", model)
        self.mesh_shader.set_mat3("u_normal_mat", math3d.normal_matrix(model))
        self.mesh_shader.set_vec4("u_color", color[0], color[1], color[2], alpha)
        self.mesh_shader.set_float("u_emissive", emissive)
        self.mesh_shader.set_float("u_unlit", 1.0 if unlit else 0.0)
        mesh.draw()

    def _draw_room(self, time: float) -> None:
        self._draw(self.room_mesh, (0, 0, 0), 1.0, ROOM_COLOR, 0.06)
        self._draw(
            self.floor_mesh, (0, 0.01, -6.0), (24.0, 1.0, 28.0), FLOOR_COLOR, 0.02
        )
        pulse = 1.05 + 0.22 * math.sin(time * 1.4)
        for pos, scale, color, emissive in _BASE_NEON:
            self._draw(self.cube_mesh, pos, scale, color, emissive)
        for x in (-11.9, 11.9):
            self._draw(
                self.cube_mesh, (x, 6.9, -6), (0.06, 0.06, 27.2), VIOLET, 0.9 * pulse
            )
        for x in (-6.2, 6.2):
            self._draw(
                self.cube_mesh, (x, 7.88, -6), (0.12, 0.05, 25.0), CYAN, 0.85 * pulse
            )
        for z in (-16.0, -8.0, 0.0):
            self._draw(
                self.cube_mesh, (0, 7.87, z), (11.6, 0.04, 0.08), MAGENTA, 0.55 * pulse
            )
        for idx, (x, z) in enumerate(
            ((-10.6, -16.0), (10.6, -16.0), (-10.6, -2.0), (10.6, -2.0))
        ):
            self._draw(self.cube_mesh, (x, 4.0, z), (0.7, 8.0, 0.7), METAL, 0.1)
            strip_x = x + (0.38 if x < 0 else -0.38)
            self._draw(
                self.cube_mesh,
                (strip_x, 4.0, z),
                (0.05, 7.4, 0.05),
                CYAN if idx % 2 == 0 else MAGENTA,
                1.5,
            )
            self._draw(self.cube_mesh, (x, 7.72, z), (1.15, 0.16, 1.15), VIOLET, 0.55)

    def _draw_decor(self, time: float) -> None:
        pulse = 1.0 + 0.18 * math.sin(time * 1.6)
        for cx in (-8.6, 8.6):
            self._frame_rect((cx, 3.1, -19.86), (3.4, 3.9), CYAN)
            self._draw(
                self.cube_mesh, (cx, 3.1, -19.88), (3.2, 3.7, 0.05), PANEL_DARK, 0.04
            )
            for offset in (-1.0, 0.0, 1.0):
                self._draw(
                    self.cube_mesh,
                    (cx, 3.1 + offset, -19.8),
                    (2.2, 0.035, 0.03),
                    CYAN if offset else MAGENTA,
                    0.55 * pulse,
                )
        for side in (-1, 1):
            x = side * 11.88
            self._draw(
                self.cube_mesh, (x, 3.6, -9.5), (0.05, 4.4, 5.4), PANEL_DARK, 0.05
            )
            self._frame_rect(
                (x - side * 0.02, 3.6, -9.5), (5.4, 4.4), MAGENTA, is_z=True
            )
            for index, z in enumerate((-13.0, -9.0, -5.0)):
                self._draw(
                    self.cube_mesh,
                    (x - side * 0.05, 3.2, z),
                    (0.04, 0.05, 4.6),
                    CYAN if index % 2 == 0 else MAGENTA,
                    0.75 * pulse,
                    rotation=(0.32 * side, 0.0, 0.0),
                )
        gate_z = -14.5
        for gx, gy, gw, gh, gcol, gem in _GATE_BARS:
            self._draw(self.cube_mesh, (gx, gy, gate_z), (gw, gh, 0.1), gcol, gem)
        for x in (-7.4, 7.4):
            for y in (0.7, 5.3):
                sx = 0.55 if x > 0 else -0.55
                sy = 0.55 if y > 5 else -0.55
                self._draw(
                    self.cube_mesh,
                    (x + sx / 2, y, gate_z),
                    (0.55, 0.05, 0.05),
                    MAGENTA,
                    1.2,
                )
                self._draw(
                    self.cube_mesh,
                    (x, y + sy / 2, gate_z),
                    (0.05, 0.55, 0.05),
                    MAGENTA,
                    1.2,
                )
        for index in range(-6, 7):
            height = 0.16 if index % 3 else 0.28
            self._draw(
                self.cube_mesh,
                (index * 1.05, 5.52, gate_z),
                (0.025, height, 0.025),
                CYAN,
                0.9,
            )
        scan_y = 0.95 + time * 0.85 % 4.05
        self._draw(
            self.cube_mesh, (0, scan_y, gate_z + 0.1), (14.0, 0.022, 0.022), CYAN, 2.2
        )
        for index, (x, y, z, color, radius) in enumerate(_ORBS):
            bob = math.sin(time * 0.9 + index * 2.1) * 0.12
            self._draw(self.sphere_mesh, (x, y + bob, z), radius, color, 1.8)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDisable(GL.GL_CULL_FACE)
        self.mesh_shader.set_float("u_unlit", 1.0)
        self.mesh_shader.set_float("u_emissive", 0.0)
        self._draw(
            self.grid_mesh,
            (0, 0, 0),
            1.0,
            (0.04, 0.42, 0.58),
            0.0,
            unlit=True,
            alpha=0.3,
        )
        self._draw(self.ring_mesh, (0, 0, -6), 1.0, CYAN, 0.0, unlit=True, alpha=0.55)
        self._draw(
            self.ring_inner_mesh, (0, 0, -6), 1.0, MAGENTA, 0.0, unlit=True, alpha=0.75
        )
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_CULL_FACE)

    def _draw_targets(self, targets, time: float) -> None:
        for target in targets:
            if not target.alive:
                continue
            scale = float(target.render_scale)
            if scale <= 0.01:
                continue
            color = target.render_color
            if target.kind == "disc":
                normal = math3d.normalize(self._camera_pos - target.position)
                model = math3d.facing_matrix(
                    target.position, normal, float(target.radius) * scale * 1.05
                )
                self._draw_model(self.disc_mesh, model, color, 1.25)
            elif target.kind == "geometric":
                rotation = (
                    time * 0.75 + target.id * 0.37,
                    time * 1.1 + target.id * 0.61,
                    time * 0.5 + target.id * 0.23,
                )
                self._draw(
                    self.cube_mesh,
                    target.position,
                    float(target.radius) * scale * 1.15,
                    color,
                    0.95,
                    rotation=rotation,
                )
            else:
                self._draw(
                    self.sphere_mesh,
                    target.position,
                    float(target.radius) * scale,
                    color,
                    1.15,
                )

    def _draw_tracers(self, effects) -> None:
        if not effects or not effects.tracers:
            return
        self.mesh_shader.use()
        self.mesh_shader.set_mat4("u_view_proj", self._view_proj)
        self.mesh_shader.set_vec3v("u_camera_pos", self._camera_pos)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDisable(GL.GL_CULL_FACE)
        for tracer in effects.tracers:
            model = math3d.beam_matrix(tracer.start, tracer.end, tracer.width)
            fade = 1.0 - tracer.progress
            self._draw_model(
                self.cube_mesh, model, tracer.color, 0.0, unlit=True, alpha=0.85 * fade
            )

    def _frame_rect(
        self,
        center: tuple[float, float, float],
        size: tuple[float, float],
        color,
        is_z: bool = False,
    ) -> None:
        cx, cy, cz = center
        w, h = size
        hw, hh = (w / 2, h / 2)
        t = 0.06
        if is_z:
            self._draw(self.cube_mesh, (cx, cy + hh, cz), (t, t, w), color, 0.9)
            self._draw(self.cube_mesh, (cx, cy - hh, cz), (t, t, w), color, 0.9)
            self._draw(self.cube_mesh, (cx, cy, cz - hw), (t, h, t), color, 0.9)
            self._draw(self.cube_mesh, (cx, cy, cz + hw), (t, h, t), color, 0.9)
        else:
            self._draw(self.cube_mesh, (cx, cy + hh, cz), (w, t, t), color, 1.0)
            self._draw(self.cube_mesh, (cx, cy - hh, cz), (w, t, t), color, 1.0)
            self._draw(self.cube_mesh, (cx - hw, cy, cz), (t, h, t), color, 1.0)
            self._draw(self.cube_mesh, (cx + hw, cy, cz), (t, h, t), color, 1.0)

    def _draw_glows(self, time: float, targets=(), effects=None) -> None:
        self._draw_tracers(effects)
        self.billboard_shader.use()
        self.billboard_shader.set_mat4("u_view_proj", self._view_proj)
        self.billboard_shader.set_int("u_texture", 0)
        self.billboard_shader.set_vec3v("u_right", self._axes_right)
        self.billboard_shader.set_vec3v("u_up", self._axes_up)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        self.glow_texture.bind()
        GL.glBindVertexArray(self.billboard_vao)
        self._glow((-7.4, 5.3, -14.4), (1.5, 1.5), CYAN, 0.55)
        self._glow((7.4, 5.3, -14.4), (1.5, 1.5), CYAN, 0.55)
        self._glow((-7.4, 0.7, -14.4), (1.3, 1.3), MAGENTA, 0.45)
        self._glow((7.4, 0.7, -14.4), (1.3, 1.3), MAGENTA, 0.45)
        for x in (-6.2, 6.2):
            for z in (-16.0, -10.0, -4.0, 2.0):
                self._glow((x, 7.8, z), (3.2, 1.3), CYAN, 0.3)
        for index, (x, y, z, color, radius) in enumerate(
            (
                (-9.1, 5.9, -18.4, CYAN, 0.28),
                (9.1, 5.9, -18.4, VIOLET, 0.24),
                (0.0, 6.6, -19.1, MAGENTA, 0.2),
            )
        ):
            bob = math.sin(time * 0.9 + index * 2.1) * 0.12
            self._glow((x, y + bob, z), (radius * 7.0, radius * 7.0), color, 0.45)
        self._glow((0.0, 0.2, -6.0), (5.5, 5.5), CYAN, 0.1)
        self._glow((0.0, 3.0, -19.6), (11.0, 6.0), VIOLET, 0.08)
        for target in targets:
            if not target.alive:
                continue
            scale = float(target.render_scale)
            if scale <= 0.01:
                continue
            glow_size = float(target.radius) * (4.6 + 1.8 * scale)
            intensity = 0.2 + 0.3 * float(target.flash_strength) + 0.1 * (1.0 - scale)
            self._glow(
                target.position, (glow_size, glow_size), target.render_color, intensity
            )
        if effects is not None:
            for flash in effects.flashes:
                fade = 1.0 - flash.progress
                size = flash.size * (1.0 + 0.8 * flash.progress)
                self._glow(flash.position, (size, size), flash.color, 0.95 * fade)
            for pulse in effects.pulses:
                fade = (1.0 - pulse.progress) ** 1.4
                size = pulse.size
                self._glow(pulse.position, (size, size), pulse.color, 0.55 * fade)
            for particle in effects.particles:
                fade = 1.0 - particle.progress
                size = particle.size * 2.4
                self._glow(particle.position, (size, size), particle.color, 0.9 * fade)
        GL.glBindVertexArray(0)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_CULL_FACE)

    def _glow(self, center, size, color, intensity: float) -> None:
        self.billboard_shader.set_vec3("u_center", *center)
        self.billboard_shader.set_vec2("u_size", *size)
        self.billboard_shader.set_vec4(
            "u_color", color[0], color[1], color[2], intensity
        )
        GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
