#version 330 core

in vec3 v_world_pos;
in vec3 v_normal;

uniform vec4 u_color;
uniform vec3 u_camera_pos;
uniform float u_emissive;
uniform float u_unlit;
uniform float u_fog_density;

out vec4 frag_color;

void main() {
    vec3 base = u_color.rgb;
    vec3 color;

    if (u_unlit > 0.5) {
        color = base;
    } else {
        vec3 n = normalize(v_normal);
        vec3 view_dir = normalize(u_camera_pos - v_world_pos);
        vec3 key_dir = normalize(vec3(-0.40, 0.90, 0.35));
        vec3 fill_dir = normalize(vec3(0.70, 0.20, -0.60));

        float key = max(dot(n, key_dir), 0.0);
        float fill = max(dot(n, fill_dir), 0.0);
        float rim = pow(1.0 - max(dot(n, view_dir), 0.0), 3.0);

        color = base * (0.20 + 0.62 * key);
        color += base * vec3(0.22, 0.45, 0.85) * fill * 0.35;
        color += base * u_emissive;
        color += vec3(0.05, 0.55, 0.80) * rim * (0.18 + u_emissive * 0.25);
    }

    float distance_to_eye = length(u_camera_pos - v_world_pos);
    float fog = 1.0 - exp(-u_fog_density * u_fog_density * distance_to_eye * distance_to_eye);
    color = mix(color, vec3(0.012, 0.022, 0.045), clamp(fog, 0.0, 0.92));

    frag_color = vec4(color, u_color.a);
}
