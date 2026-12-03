#version 330 core

layout(location = 0) in vec2 a_corner;

uniform mat4 u_view_proj;
uniform vec3 u_center;
uniform vec3 u_right;
uniform vec3 u_up;
uniform vec2 u_size;

out vec2 v_uv;

void main() {
    vec3 world = u_center + u_right * (a_corner.x * u_size.x) + u_up * (a_corner.y * u_size.y);
    v_uv = a_corner + vec2(0.5);
    gl_Position = u_view_proj * vec4(world, 1.0);
}
