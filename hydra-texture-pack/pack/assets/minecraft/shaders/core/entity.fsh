#version 330

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:globals.glsl>

uniform sampler2D Sampler0;

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
#ifdef PER_FACE_LIGHTING
in vec4 vertexPerFaceColorBack;
in vec4 vertexPerFaceColorFront;
#else
in vec4 vertexColor;
#endif
in vec4 lightMapColor;
in vec4 overlayColor;
in vec2 texCoord0;

out vec4 fragColor;

void main() {
    vec4 color = texture(Sampler0, texCoord0);

    // Poison Hydra: see-through, arrow-shaped waves sliding down worn armor.
    if (textureSize(Sampler0, 0) == ivec2(64, 32) && color.a > 0.0 && color.a < 0.1
            && ivec4(round(texelFetch(Sampler0, ivec2(0), 0) * 255.0)) == ivec4(71, 13, 200, 3)) {
        ivec2 texel = ivec2(floor(texCoord0 * vec2(64.0, 32.0)));
        bool head = texel.y >= 8 && texel.y < 16;
        if (!head && texel.y < 20) discard;
        // Middle of the body-part side this texel is on: 8 wide on head, chest and back.
        float centre = float(texel.x / 4 * 4) + 1.5;
        if (head) centre = float(texel.x / 8 * 8) + 3.5;
        else if (texel.x >= 20 && texel.x < 28) centre = 23.5;
        else if (texel.x >= 32 && texel.x < 40) centre = 35.5;
        float slide = floor(GameTime * 24000.0 * 0.25);     // 5 texels a second
        int step = int(mod(float(texel.y) + floor(abs(float(texel.x) - centre)) - slide, 8.0));
        float opacity = float[8](0.0, 0.0, 0.0, 0.12, 0.24, 0.36, 0.48, 0.62)[step];
        if (opacity == 0.0) discard;
        vec3 venom = step == 7 ? vec3(196, 255, 120) : step == 6 ? vec3(112, 196, 72) : vec3(82, 146, 58);
        color = vec4(mix(color.rgb, venom / 255.0, opacity), 1.0);
    }
#ifdef ALPHA_CUTOUT
    if (color.a < ALPHA_CUTOUT) {
        discard;
    }
#endif
#ifdef PER_FACE_LIGHTING
    color *= (gl_FrontFacing ? vertexPerFaceColorFront : vertexPerFaceColorBack) * ColorModulator;
#else
    color *= vertexColor * ColorModulator;
#endif
#ifndef NO_OVERLAY
    color.rgb = mix(overlayColor.rgb, color.rgb, overlayColor.a);
#endif
#ifndef EMISSIVE
    color *= lightMapColor;
#endif
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
