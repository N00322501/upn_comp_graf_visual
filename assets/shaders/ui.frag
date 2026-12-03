#version 330 core

in vec2 v_uv;

uniform sampler2D u_texture;
uniform vec4 u_color;

out vec4 frag_color;

void main() {
    float alpha = texture(u_texture, v_uv).a;
    frag_color = vec4(u_color.rgb, u_color.a * alpha);
}
