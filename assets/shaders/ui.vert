#version 330 core

layout(location = 0) in vec2 a_position;
layout(location = 1) in vec2 a_uv;

uniform vec2 u_window;
uniform vec4 u_rect;
uniform vec4 u_uv_rect;

out vec2 v_uv;

void main() {
    vec2 pixel = u_rect.xy + a_position * u_rect.zw;
    vec2 ndc = vec2(
        (pixel.x / u_window.x) * 2.0 - 1.0,
        1.0 - (pixel.y / u_window.y) * 2.0
    );
    v_uv = u_uv_rect.xy + a_uv * u_uv_rect.zw;
    gl_Position = vec4(ndc, 0.0, 1.0);
}
