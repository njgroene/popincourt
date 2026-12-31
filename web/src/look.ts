// Look pass, version 0: ink and watercolour on paper.
//
// The main render writes two RGBA8 targets (WebGL2 MRT, no extensions needed):
//   target 0: rgb = wash colour as it would sit on white paper, a = surface id (0 = bare paper)
//   target 1: rg = view-space normal (octahedral), ba = view depth / far, packed in 16 bits
// One full-screen pass then draws the ink lines (edges of depth, normal and surface id, wobbled by a
// screen-anchored noise field), a cool ambient shadow wash, the fade to paper and the paper grain.
// Full-screen passes beyond the main render: 1.

import * as pc from 'playcanvas';
import { tradeShader, tradeTable } from './trades';

export const PAPER = [0.957, 0.937, 0.894] as const; // #f4efe4
export const FAR = 300; // metres; depth range of the packed depth and the camera far plane
export const FADE_END = 250; // geometry is fully paper by this distance

const meshVS = /* glsl */ `
attribute vec3 aPosition;
attribute vec3 aNormal;
attribute vec4 aColor;
attribute vec2 aUv0;
attribute vec2 aUv1;
uniform mat4 matrix_model;
uniform mat4 matrix_view;
uniform mat4 matrix_viewProjection;
varying vec3 vWorld;
varying vec3 vNormalW;
varying vec3 vNormalV;
varying float vDepth;
varying vec4 vColor;
varying vec2 vUv0;
varying vec2 vUv1;
varying float vShop;        // the place a front, a name or a terrace table goes by (its row in hours.json); 0 = none
uniform sampler2D uHours;   // who is open now: one texel per place, 256 to a line
uniform float uHoursRows;   // line count, zero when absent, negative in an all-open picture
uniform float uRow0;        // a place is numbered inside its cell: what this cell's numbers are counted from (index.json: rows)
void main(void) {
    vec4 world = matrix_model * vec4(aPosition, 1.0);
    vWorld = world.xyz;
    vNormalW = mat3(matrix_model) * aNormal;
    vNormalV = mat3(matrix_view) * vNormalW;
    vDepth = -(matrix_view * world).z;
    vColor = aColor;
    vUv0 = aUv0;
    gl_Position = matrix_viewProjection * world;
    // A shopfront carries its place next to the facade's length and height (export.py: SHOP_CODE); it is taken
    // out here, where the numbers are still exact. A terrace table and a letter of a name carry it as (row, mark).
    vec2 uv1 = aUv1;
    float row = 0.0;
    float cls = floor(aColor.r * 255.0 / 40.0 + 0.5), code = floor(aColor.a * 255.0 + 0.5);
    if (cls < 0.5 && code > 180.0 && code < 253.0) {
        float lo = floor(uv1.x / 512.0), hi = floor(uv1.y / 262144.0);
        row = lo + 2048.0 * hi;
        if (row > 0.5) row += uRow0;
        uv1 -= vec2(512.0 * lo, 262144.0 * hi);
    } else if (cls > 5.5 && uv1.x > 0.5 && abs(uv1.x - floor(uv1.x + 0.5)) < 0.002 && min(abs(uv1.y - 7.0), abs(uv1.y - 8.0)) < 0.002) {
        // (exactly a row and a mark: a tree's crown carries its radius and half-height here, and a crown between 13
        // and 17 m high was once taken for a terrace's table, and went in with it when that place shut)
        row = uv1.x + uRow0;
        // the tables of a terrace are taken in while the place is shut
        if (uv1.y < 7.5 && uHoursRows > 0.5
            && textureLod(uHours, vec2((mod(row, 256.0) + 0.5) / 256.0, (floor(row / 256.0) + 0.5) / uHoursRows), 0.0).r < 0.5) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        uv1 = vec2(0.0);
    }
    vUv1 = uv1;
    vShop = row;
}`;

const meshFS = /* glsl */ `
uniform sampler2D uPaper;
uniform sampler2D uGlyphs;
uniform float uLook;
uniform float uDebug;
uniform float uGraffiti;     // how strongly graffiti shows (?graffiti=, 1 by default): scales each work's own opacity
uniform float uFar;
// the hour, the weather and the season (sky.ts): by default a clear summer day, which changes nothing
uniform vec3 uAmbient;      // the wash every unlit surface takes: white by day, deep blue at night
uniform vec4 uSeason;       // x autumn leaves, y bare trees, z snow lying, w wet ground
uniform float uGlow;        // how far lamps and windows are lit
uniform vec3 uSkyRef;       // what a puddle shows of the sky, before the hour's wash
uniform sampler2D uLights;  // lamp light over the area, seen from above
uniform vec4 uLightBox;     // its corner (x, z) and 1 / its size
uniform sampler2D uFloods;  // the floodlit monuments, seen from above in the same box: 1 on a monument's own ground, less round its foot
uniform float uFloodOn;     // how far their projectors are on: after dark, until one in the morning
// the sun (sun.ts): without it, an even light from one fixed side
uniform vec4 uSun;          // the direction to the sun, and how strong its shadows are
uniform vec3 uSunTint;      // the wash sunlit surfaces take: barely warm by day, orange at dusk
uniform sampler2D uShade;   // the height below which a point is in a building's shadow, seen from above
uniform sampler2D uTreeShade;   // the trees' shadows on the ground
uniform vec4 uShadeBox;     // their corner (x, z) and 1 / their size
uniform vec4 uShear;        // how the first is laid out: each column (or row) shifted along the sun's rays
uniform sampler2D uHours;   // who is open now: one texel per place, 256 to a line
uniform float uHoursRows;   // line count, zero when absent, negative in an all-open picture
uniform float uHome;        // the share of windows lit at night: more in the evening, few in the small hours
uniform vec4 uDoorAt[4];    // the doors drawn by hand that stand nearest (doors.json): the middle of the threshold (x, z), the way the wall faces
uniform vec4 uDoorS[4];     // each one's opening (gatePart's S; x = 0: none)
uniform vec4 uDoorL[4];     // and its leaves (gatePart's L)
uniform vec4 uHouseAt[4];   // the house fronts drawn by hand that stand nearest (doors.json, kind "house"): the middle of the front (x, z), the way it faces
uniform vec4 uHouseS[4];    // each one's half width, ground storey, storeys of timber, eave (houseFront's S; x = 0: none)
uniform vec4 uHouseL[4];    // and its washes, pattern, windows, jetty and gable (houseFront's L); an entresol entry has L.y = 10 + how it reads
varying float vShop;
varying vec3 vWorld;
varying vec3 vNormalW;
varying vec3 vNormalV;
varying float vDepth;
varying vec4 vColor;
varying vec2 vUv0;
varying vec2 vUv1;

const vec3 SHADOW = vec3(0.80, 0.82, 0.94);          // cool blue-violet wash, never grey
const vec3 LIGHT_DIR = vec3(0.42, 0.80, 0.43);       // one fixed soft daylight, when the sun is not out
const vec3 CAST = vec3(0.66, 0.71, 0.90);            // the wash of a shadow the sun throws: deeper, still blue-violet

vec2 octEncode(vec3 n) {
    n /= (abs(n.x) + abs(n.y) + abs(n.z));
    vec2 e = n.z >= 0.0 ? n.xy : (1.0 - abs(n.yx)) * vec2(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0);
    return e * 0.5 + 0.5;
}

vec3 wallColour(float k) {
    if (k < 0.5) return vec3(0.930, 0.880, 0.760);   // cream stone
    if (k < 1.5) return vec3(0.925, 0.850, 0.700);   // pale ochre
    if (k < 2.5) return vec3(0.950, 0.932, 0.885);   // off-white plaster
    if (k < 3.5) return vec3(0.885, 0.860, 0.810);   // warm grey stone
    return vec3(0.935, 0.865, 0.800);                // rose sand
}

// The period a building is of (pipeline/eras.py), 1 to 8; 0 = none known, the one old rule. It sets the width
// of a window bay (the same table as export.py: BAY_WIDTH), the wash of the wall and how the front is drawn.
float bayWidth(float e, float h) {
    float k = mod(h, 4.0);
    return e < 0.5 ? 2.30 + k * 0.22 : e < 1.5 ? 1.90 + k * 0.12 : e < 2.5 ? 2.45 + k * 0.12 : e < 3.5 ? 2.35 + k * 0.14
         : e < 4.5 ? 2.50 + k * 0.16 : e < 5.5 ? 3.00 + k * 0.24 : e < 6.5 ? 3.40 + k * 0.34 : e < 7.5 ? 3.00 + k * 0.28 : 3.20 + k * 0.36;
}

// is this front of brick? One in three of those of 1895-1914 (on the boulevards stone still led), two in three between the wars.
bool brickFront(float e, float h) { return e > 3.5 && e < 5.5 && (e < 4.5 ? mod(h, 3.0) > 1.5 : mod(h, 3.0) < 1.5); }

vec3 eraWall(float e, float h) {
    float k = mod(floor(h / 4.0), 4.0);
    // the stone and plaster washes were set against street photographs of dated fronts (pipeline/reference.py): boulevard
    // stone is a pale cream, greyer where it has not been cleaned; faubourg plaster is whitewashed, seldom coloured
    if (e < 1.5) return k < 0.5 ? vec3(0.958, 0.948, 0.918) : k < 1.5 ? vec3(0.948, 0.928, 0.878) : k < 2.5 ? vec3(0.920, 0.914, 0.892) : vec3(0.942, 0.902, 0.826);   // plaster
    if (e < 2.5) return k < 1.5 ? vec3(0.950, 0.932, 0.878) : k < 2.5 ? vec3(0.945, 0.920, 0.852) : vec3(0.928, 0.918, 0.882);                                      // cut stone
    if (e < 3.5) return k < 0.5 ? vec3(0.950, 0.932, 0.878) : k < 1.5 ? vec3(0.912, 0.902, 0.870) : k < 2.5 ? vec3(0.954, 0.942, 0.905) : vec3(0.942, 0.912, 0.836);   // stone or plaster
    if (e < 4.5) return !brickFront(e, h) ? vec3(0.946, 0.926, 0.868) : k < 1.5 ? vec3(0.850, 0.640, 0.540) : k < 2.5 ? vec3(0.895, 0.790, 0.610) : vec3(0.830, 0.670, 0.560);   // brick, red or yellow
    if (e < 5.5) return !brickFront(e, h) ? vec3(0.930, 0.910, 0.860) : k < 1.5 ? vec3(0.820, 0.600, 0.500) : k < 2.5 ? vec3(0.880, 0.770, 0.590) : vec3(0.800, 0.650, 0.560);
    if (e < 6.5) return k < 0.5 ? vec3(0.920, 0.920, 0.905) : k < 1.5 ? vec3(0.865, 0.870, 0.865) : k < 2.5 ? vec3(0.905, 0.885, 0.835) : vec3(0.880, 0.890, 0.900);   // concrete, render
    if (e < 7.5) return k < 0.5 ? vec3(0.945, 0.942, 0.930) : k < 1.5 ? vec3(0.915, 0.885, 0.825) : k < 2.5 ? vec3(0.910, 0.855, 0.815) : vec3(0.880, 0.880, 0.870);   // pale cladding
    return k < 0.5 ? vec3(0.950, 0.950, 0.945) : k < 1.5 ? vec3(0.830, 0.710, 0.570) : k < 2.5 ? vec3(0.640, 0.670, 0.710) : vec3(0.900, 0.880, 0.840);                // white, timber, zinc
}

vec3 carPaint(float h) {
    float k = mod(h, 7.0);
    return k < 0.5 ? vec3(0.860, 0.865, 0.850) : k < 1.5 ? vec3(0.600, 0.630, 0.670) : k < 2.5 ? vec3(0.400, 0.430, 0.520)
         : k < 3.5 ? vec3(0.730, 0.760, 0.690) : k < 4.5 ? vec3(0.760, 0.520, 0.450) : k < 5.5 ? vec3(0.880, 0.840, 0.740)
         : vec3(0.520, 0.600, 0.640);
}

// What the walkers wear (pipeline/life.py): livelier than the cars, so that a figure is found on a pale pavement.
vec3 clothPaint(float h) {
    float k = mod(h, 12.0);
    return k < 0.5 ? vec3(0.300, 0.360, 0.520) : k < 1.5 ? vec3(0.800, 0.420, 0.300) : k < 2.5 ? vec3(0.880, 0.700, 0.340)
         : k < 3.5 ? vec3(0.360, 0.520, 0.420) : k < 4.5 ? vec3(0.560, 0.380, 0.500) : k < 5.5 ? vec3(0.560, 0.700, 0.820)
         : k < 6.5 ? vec3(0.920, 0.880, 0.780) : k < 7.5 ? vec3(0.360, 0.370, 0.420) : k < 8.5 ? vec3(0.860, 0.600, 0.600)
         : k < 9.5 ? vec3(0.780, 0.620, 0.440) : k < 10.5 ? vec3(0.340, 0.560, 0.600) : vec3(0.720, 0.300, 0.280);
}

// ---- Bakeries. Matching entries across the three tables describe one shop (sheet.ts).
// A: surface (see facing), body and trim paints, fascia (plain, rule, steps, light box).
// B: head (plain, fan, radius, grid, wheat, diamonds, steps), base (panel, rib, check,
// brass, low, waves), door (units left/right/centre, tens glass/panel/pair/oculus),
// awning (none, festoon, stripes, words, bonnets, plain).
// C: stock (sticks, boules, tarts, mixed, cake case), closure (boards, linen, grille,
// roller), lamps (none, globe, cone, cluster), cloth paint. Picks and letters in export.py.
uniform vec2 uFront;        // for pictures: x design (-1 by rule), y 1 food shops as bakeries, 2 ordinary shops as galleries, 3 trades by lot
const vec3 PAINT[28] = vec3[28](
    vec3(0.240, 0.400, 0.320), vec3(0.520, 0.210, 0.240), vec3(0.210, 0.290, 0.480), vec3(0.940, 0.900, 0.790),   // 0 carriage green, bordeaux, navy, cream
    vec3(0.170, 0.170, 0.220), vec3(0.880, 0.710, 0.370), vec3(0.740, 0.290, 0.230), vec3(0.920, 0.740, 0.720),   // 4 black, ochre, oxblood, powder pink
    vec3(0.500, 0.630, 0.510), vec3(0.640, 0.780, 0.880), vec3(0.955, 0.955, 0.940), vec3(0.870, 0.870, 0.860),   // 8 sage, sky faience, white, grey marble
    vec3(0.890, 0.830, 0.710), vec3(0.520, 0.370, 0.290), vec3(0.870, 0.750, 0.570), vec3(0.280, 0.300, 0.340),   // 12 travertine, brown stoneware, pale oak, anthracite
    vec3(0.870, 0.710, 0.360), vec3(0.930, 0.560, 0.250), vec3(0.250, 0.420, 0.700), vec3(0.640, 0.410, 0.350),   // 16 gilt, orange, royal blue, red granito
    vec3(0.890, 0.760, 0.450), vec3(0.240, 0.480, 0.500),                                                        // 20 gold mosaic, teal
    vec3(0.64,0.82,0.76), vec3(0.82,0.85,0.61), vec3(0.32,0.18,0.29), // celadon, pistachio, plum
    vec3(0.99,0.86,0.54), vec3(0.64,0.27,0.18), vec3(0.34,0.39,0.19)); // butter, clay, olive
const vec4 BK_A[20] = vec4[20](
    vec4(0.0, 1.0, 16.0, 1.0), vec4(7.0, 13.0, 3.0, 0.0), vec4(3.0, 22.0, 0.0, 1.0), vec4(0.0, 2.0, 3.0, 1.0),
    vec4(2.0, 20.0, 4.0, 2.0), vec4(0.0, 10.0, 6.0, 1.0), vec4(1.0, 4.0, 16.0, 1.0), vec4(0.0, 0.0, 3.0, 0.0),
    vec4(4.0, 23.0, 24.0, 2.0), vec4(3.0, 18.0, 10.0, 1.0), vec4(5.0, 19.0, 3.0, 3.0), vec4(6.0, 25.0, 13.0, 0.0),
    vec4(5.0, 1.0, 11.0, 0.0), vec4(4.0, 24.0, 7.0, 0.0), vec4(7.0, 26.0, 17.0, 2.0), vec4(8.0, 15.0, 14.0, 0.0),
    vec4(7.0, 14.0, 4.0, 0.0), vec4(3.0, 7.0, 24.0, 0.0), vec4(0.0, 27.0, 20.0, 1.0), vec4(2.0, 10.0, 18.0, 2.0));
const vec4 BK_B[20] = vec4[20](
    vec4(1.0, 0.0, 2.0, 0.0), vec4(0.0, 1.0, 1.0, 3.0), vec4(2.0, 2.0, 0.0, 0.0), vec4(3.0, 0.0, 11.0, 1.0),
    vec4(4.0, 3.0, 2.0, 0.0), vec4(0.0, 0.0, 0.0, 4.0), vec4(1.0, 3.0, 22.0, 0.0), vec4(5.0, 2.0, 10.0, 0.0),
    vec4(6.0, 4.0, 31.0, 0.0), vec4(2.0, 5.0, 30.0, 0.0), vec4(0.0, 1.0, 1.0, 0.0), vec4(0.0, 4.0, 2.0, 2.0),
    vec4(0.0, 1.0, 0.0, 3.0), vec4(2.0, 4.0, 22.0, 0.0), vec4(0.0, 1.0, 1.0, 5.0), vec4(3.0, 4.0, 0.0, 0.0),
    vec4(2.0, 1.0, 2.0, 0.0), vec4(0.0, 2.0, 1.0, 4.0), vec4(4.0, 0.0, 12.0, 0.0), vec4(0.0, 5.0, 0.0, 5.0));
const vec4 BK_C[20] = vec4[20](
    vec4(0.0, 0.0, 1.0, 0.0), vec4(1.0, 1.0, 2.0, 3.0), vec4(2.0, 2.0, 3.0, 0.0), vec4(3.0, 0.0, 2.0, 2.0),
    vec4(0.0, 3.0, 0.0, 0.0), vec4(2.0, 1.0, 1.0, 6.0), vec4(3.0, 2.0, 3.0, 0.0), vec4(1.0, 0.0, 2.0, 0.0),
    vec4(4.0, 2.0, 1.0, 0.0), vec4(0.0, 3.0, 3.0, 0.0), vec4(4.0, 3.0, 2.0, 0.0), vec4(3.0, 2.0, 0.0, 5.0),
    vec4(1.0, 3.0, 2.0, 3.0), vec4(2.0, 1.0, 3.0, 0.0), vec4(0.0, 2.0, 1.0, 17.0), vec4(1.0, 2.0, 2.0, 0.0),
    vec4(3.0, 1.0, 2.0, 0.0), vec4(4.0, 1.0, 1.0, 24.0), vec4(1.0, 0.0, 1.0, 0.0), vec4(0.0, 3.0, 3.0, 18.0));
const float BK_PICK[108] = float[108](
    0.0, 1.0, 3.0, 5.0, 7.0, 9.0, 10.0, 12.0, 14.0, 15.0, 16.0, 19.0,
    0.0, 0.0, 1.0, 1.0, 3.0, 3.0, 7.0, 7.0, 12.0, 16.0, 18.0, 18.0,
    0.0, 0.0, 1.0, 3.0, 3.0, 5.0, 6.0, 7.0, 7.0, 12.0, 16.0, 18.0,
    0.0, 2.0, 3.0, 4.0, 4.0, 5.0, 6.0, 6.0, 7.0, 15.0, 18.0, 18.0,
    2.0, 2.0, 4.0, 4.0, 5.0, 6.0, 6.0, 7.0, 8.0, 9.0, 17.0, 18.0,
    2.0, 4.0, 6.0, 8.0, 8.0, 8.0, 9.0, 9.0, 10.0, 13.0, 15.0, 19.0,
    9.0, 10.0, 10.0, 11.0, 11.0, 12.0, 12.0, 13.0, 14.0, 15.0, 16.0, 19.0,
    10.0, 11.0, 12.0, 13.0, 13.0, 14.0, 14.0, 15.0, 16.0, 17.0, 19.0, 19.0,
    1.0, 5.0, 13.0, 14.0, 15.0, 15.0, 16.0, 16.0, 17.0, 17.0, 19.0, 19.0);
// BOULANGERIE, then PATISSERIE, in the sign alphabet (pipeline/lettering.py): the letter, where it starts, its width
const vec3 WORDS[21] = vec3[21](
    vec3(1.0, 0.00, 0.60), vec3(14.0, 0.77, 0.78), vec3(20.0, 1.72, 0.66), vec3(11.0, 2.55, 0.50), vec3(0.0, 3.22, 0.70), vec3(13.0, 4.09, 0.68),
    vec3(6.0, 4.94, 0.78), vec3(4.0, 5.89, 0.54), vec3(17.0, 6.60, 0.60), vec3(8.0, 7.37, 0.08), vec3(4.0, 7.62, 0.54),
    vec3(15.0, 0.00, 0.58), vec3(0.0, 0.75, 0.70), vec3(19.0, 1.62, 0.62), vec3(8.0, 2.41, 0.08), vec3(18.0, 2.66, 0.58), vec3(18.0, 3.41, 0.58),
    vec3(4.0, 4.16, 0.54), vec3(17.0, 4.87, 0.60), vec3(8.0, 5.64, 0.08), vec3(4.0, 5.89, 0.54));
const float WORD_W0 = 8.16, WORD_W1 = 6.43;

float hash1(float a, float b) { return fract(sin(a * 12.9898 + b * 78.233) * 43758.5453); }

// A shop front drawn by hand (config/shopfronts.yaml, pipeline/shopfronts.py): its washes, named there and
// chosen by eye, in the order of shopfronts.WASH. COLOR_0.a 165 picks one by COLOR_0.g; COLOR_0.b is what the
// wash is laid on: 0 paint, 1 mosaic, 2 veined marble, 3 slats.
const vec3 HAND[49] = vec3[49](
    vec3(0.800, 0.600, 0.340), vec3(0.640, 0.450, 0.270), vec3(0.470, 0.215, 0.160), vec3(0.330, 0.225, 0.165),   // 0 honey, oak, mahogany, walnut
    vec3(0.175, 0.165, 0.175), vec3(0.150, 0.320, 0.235), vec3(0.420, 0.160, 0.135), vec3(0.820, 0.620, 0.600),   // 4 black, bottle, oxblood, rose
    vec3(0.945, 0.905, 0.790), vec3(0.700, 0.130, 0.150), vec3(0.780, 0.360, 0.440), vec3(0.440, 0.110, 0.170),   // 8 cream, crimson, raspberry, wine
    vec3(0.430, 0.220, 0.340), vec3(0.320, 0.170, 0.250), vec3(0.470, 0.160, 0.170), vec3(0.620, 0.550, 0.480),   // 12 plum, aubergine, maroon, taupe
    vec3(0.820, 0.790, 0.720), vec3(0.965, 0.955, 0.930), vec3(0.870, 0.710, 0.370), vec3(0.180, 0.220, 0.370),   // 16 grey-beige, white, gilt, navy
    vec3(0.230, 0.240, 0.260), vec3(0.450, 0.530, 0.490), vec3(0.250, 0.460, 0.330), vec3(0.820, 0.170, 0.150),   // 20 iron, grey-green, green, red
    vec3(0.890, 0.730, 0.370), vec3(0.950, 0.880, 0.600), vec3(0.430, 0.670, 0.570), vec3(0.730, 0.510, 0.290),   // 24 ochre, pale yellow, jade, caramel
    vec3(0.890, 0.640, 0.560), vec3(0.390, 0.410, 0.450), vec3(0.640, 0.280, 0.230), vec3(0.430, 0.230, 0.190),   // 28 salmon, slate, red marble, maroon brown
    vec3(0.720, 0.830, 0.720), vec3(0.540, 0.130, 0.130), vec3(0.950, 0.680, 0.760), vec3(0.300, 0.370, 0.560),   // 32 pale green, dark red, blossom, blue
    vec3(0.880, 0.880, 0.860), vec3(0.560, 0.420, 0.300), vec3(0.260, 0.300, 0.330), vec3(0.900, 0.820, 0.660),   // 36 pale grey, brown, anthracite, sand
    vec3(0.600, 0.780, 0.250),                                                                                     // 40 lime
    vec3(0.760, 0.780, 0.800), vec3(0.980, 0.840, 0.180), vec3(0.850, 0.230, 0.580), vec3(0.180, 0.700, 0.720),   // 41 spray paint: silver, yellow, magenta, turquoise
    vec3(0.950, 0.520, 0.150), vec3(0.500, 0.320, 0.720), vec3(0.380, 0.660, 0.920), vec3(0.250, 0.700, 0.320));  // 45 orange, violet, sky, spray green

vec3 handPaint(float k, float laid, vec2 p, float px) {
    vec3 c = HAND[int(clamp(k, 0.0, 48.0))];
    float fine = 1.0 - smoothstep(0.015, 0.05, px);
    if (laid > 0.5 && laid < 1.5) {
        vec2 q = floor(p / 0.045);
        c *= 1.0 + (0.30 * hash1(q.x, q.y) - 0.15) * fine;                                           // tesserae, no two alike
        c = mix(c, vec3(0.540, 0.130, 0.130), step(0.93, hash1(q.y + 7.0, q.x)) * fine * step(0.6, c.r - c.b));   // a dark red one sown here and there in a yellow ground
    } else if (laid > 1.5 && laid < 2.5) {
        float vein = 1.0 - smoothstep(0.0, 0.05, abs(texture2D(uPaper, p * 0.11 + 0.3).g - 0.5));
        c *= 1.0 - 0.22 * vein * fine;                                                                // veined marble
    } else if (laid > 2.5) {
        float f = fract(p.y / 0.07);
        c *= 1.0 - 0.30 * step(f, 0.25) * fine;                                                      // louvres
    }
    return c;
}

// and its glass (COLOR_0.a 168, COLOR_0.g): 0 clear, 1 frosted, 2 lace half-curtains, 3 black glass. Clear glass
// is lit at night while the place is open (the mark it carries: export.py TIMED_SIGN).
vec3 handGlass(float k, vec2 p, float px) {
    if (k < 0.5) return mix(vec3(0.340, 0.380, 0.460), vec3(0.660, 0.730, 0.790), smoothstep(0.8, 2.8, p.y));
    if (k < 1.5) return vec3(0.930, 0.935, 0.925);
    if (k < 2.5) {
        vec2 q = fract(p / vec2(0.09, 0.09)) - 0.5;
        return vec3(0.965, 0.960, 0.945) * (1.0 - 0.10 * step(length(q), 0.22) * (1.0 - smoothstep(0.01, 0.04, px)));
    }
    return vec3(0.160, 0.160, 0.190);
}

// A trade's word painted on cloth or glass: how much of a stroke lies at p, which is in capital heights from
// the foot of the first letter. Strokes are drawn fatter than on a fascia, the letters being small.
float word(float which, vec2 p, float px) {
    if (p.y < -0.12 || p.y > 1.12 || p.x < -0.1) return 0.0;
    float g = -1.0, x0 = 0.0;
    for (int i = 0; i < 11; i++) {
        vec3 l = WORDS[which < 0.5 ? i : 11 + (i > 9 ? 9 : i)];
        if (p.x > l.y - 0.085 && p.x <= l.y + l.z + 0.085) { g = l.x; x0 = l.y; }
    }
    if (g < 0.0) return 0.0;
    float d = texture2D(uGlyphs, (vec2(mod(g, 8.0), floor(g / 8.0)) + (vec2(p.x - x0, p.y) + 0.2) / 1.4) / 8.0).r;
    return smoothstep(0.56, 0.68, d) * (1.0 - smoothstep(0.25, 0.6, px));
}

// What a frame is faced with, over its paint: 2 mosaic, 3 faience, 4 stone slabs, 5 small tiles, 7 slats
vec3 facing(float frame, vec3 c, vec2 p, float px) {
    float fine = 1.0 - smoothstep(0.015, 0.05, px);
    if (frame < 1.5 || frame > 7.5 || (frame > 5.5 && frame < 6.5)) return c;
    if (frame < 2.5) {
        vec2 q = floor(p / 0.05);
        return c * (1.0 + (0.34 * hash1(q.x, q.y) - 0.17) * fine);                                   // tesserae, no two alike
    }
    if (frame < 3.5) {
        vec2 q = floor(p / 0.15), f = fract(p / 0.15);
        float joint = max(step(f.x, 0.09), step(f.y, 0.09)) * fine;
        return mix(c * (0.96 + 0.08 * hash1(q.x, q.y)), vec3(0.960, 0.955, 0.930), joint);          // glazed tiles, pale joints
    }
    if (frame < 4.5) {
        vec2 f = fract(vec2(p.x / 0.90, (p.y - 0.25) / 0.66));
        float joint = max(step(f.x, 0.022), step(f.y, 0.03)) * fine;
        float vein = 1.0 - smoothstep(0.0, 0.05, abs(texture2D(uPaper, p * 0.047 + 0.3).g - 0.5));
        return c * (1.0 - 0.16 * vein) * (1.0 - 0.30 * joint);                                       // slabs: a joint, a few veins
    }
    if (frame < 5.5) {
        vec2 q = floor(p / vec2(0.065, 0.22)), f = fract(p / vec2(0.065, 0.22));
        float joint = max(step(f.x, 0.16), step(f.y, 0.06)) * fine;
        return c * (0.90 + 0.20 * hash1(q.x, q.y) * fine) * (1.0 - 0.25 * joint);                   // upright stoneware tiles
    }
    float q = floor(p.x / 0.095), f = fract(p.x / 0.095);
    return c * (0.94 + 0.12 * hash1(q, 3.0) * fine) * (1.0 - 0.32 * step(f, 0.13) * fine);          // slats and the gaps between
}

// Display relative to counter height. Keep the whole display in the paint layer:
// the ink pass outlines its silhouette against the light, not each score in a loaf.
vec4 baked(float stock, float x, float y, float seed, vec3 wood, float fine) {
    vec3 crust = vec3(0.90,0.54,0.20), flour = vec3(1.0,0.87,0.57), dark = vec3(0.31,0.20,0.18);
    if (y < 0.0) return vec4(y > -0.055 ? dark : y > -0.10 ? flour : wood * 0.82, 0.88);
    // Each 64 cm board holds a basket, a salver or two loaves abreast.
    float bin = floor(x/0.64+0.5), u = x-bin*0.64;
    bool centre = mod(bin,3.0)==0.0;
    if (stock == 2.0 && centre) {
        // A cake on a raised salver, with a second tier and a crown of berries.
        float a = abs(u);
        if (y<0.24 && a<0.019+max(0.0,0.10-y*1.6)) return vec4(flour,0.94);
        if (abs(y-0.24)<0.015 && a<0.16) return vec4(dark,0.96);
        if (y>0.25 && y<0.47 && a<(y<0.36 ? 0.125 : 0.085))
            return vec4(mod(y-0.25,0.11)<0.028 ? crust : vec3(1.0,0.91,0.79),0.94);
        if (length(vec2(a-0.045,y-0.47))<0.025) return vec4(vec3(0.77,0.12,0.18),0.96);
    } else if (stock == 0.0 || (stock == 3.0 && centre)) {
        // Seven scored sticks fan out from a woven hamper.
        float pitch = 0.055+0.047*y, k = clamp(floor(u/pitch+0.5),-3.0,3.0);
        float r = hash1(bin+seed,k), dx = u-k*pitch, h = 0.60+0.05*r-0.022*abs(k);
        if (y < 0.22 && abs(u) < 0.18+0.24*y) {
            float weave = step(0.5,fract(u*12.0+floor(y*22.0)*0.5));
            return vec4(y > 0.18 ? dark : mix(crust,dark,0.32+0.23*fine*weave),0.91);
        }
        float d = length(vec2(dx, max(0.0,y-h)));
        if (d < 0.033) {
            float cut = step(0.68,fract(y*8.6-dx*7.5+r))*step(abs(dx),0.023);
            return vec4(d > 0.026 ? dark : mix(crust,flour,0.18*r+0.76*cut),0.96);
        }
    } else {
        bool cake = stock == 2.0 || stock == 4.0;
        float spacing = cake ? 0.32 : 0.36, row = floor(y/spacing), t = mod(y,spacing);
        float a = x/0.32, b = abs(fract(a)-0.5)*0.32;
        float r = hash1(floor(a)+seed,row);
        if (row < (stock == 2.0 ? 1.0 : 2.0)) {
            if (t < 0.032) return vec4(dark,0.95);
            if (cake) {
                float h = 0.12+0.065*r;
                vec3 berry = vec3(0.72,0.12,0.19);
                if (b < 0.115 && t < h) return vec4(t < h-0.03 ? mix(flour,dark,0.7*step(0.5,r)) : vec3(1.0,0.93,0.84),0.94);
                if (length(vec2(b-0.045,t-h)) < 0.026) return vec4(berry,0.96);
            } else {
                float d = length(vec2(b/0.145,(t-0.072)/(0.105+0.045*r)));
                if (d < 1.0) return vec4(d > 0.85 ? dark : mix(crust,flour,0.2*r+0.69*step(0.68,fract(a*3.0+t*3.3))),0.94);
            }
        }
    }
    return vec4(0.0);
}

// A door takes a fixed width. Divide each remaining run into equal lights,
// independently of the windows upstairs. part: paint, lit glass, closure, lamp.
vec4 front(vec4 A, vec4 B, vec4 C, float sh, float x, float SW, float v, float px,
           bool shut, float corner, out float part, out float tr) {
    part = 0.0; tr = 0.0;
    if (v>3.56) return vec4(0.0);
    vec3 body = PAINT[int(A.y)], trimC = PAINT[int(A.z)], cream = PAINT[3], ink = PAINT[4];
    float fine = 1.0-smoothstep(0.016,0.065,px), edge = min(x,SW-x);
    vec3 surface = facing(A.x,body,vec2(x,v),px);
    if (v > 2.89) {
        float e = min(edge,0.33-abs(v-3.23));
        if (A.w == 3.0 && e > 0.05) { part = 3.0; return vec4(cream,0.92); }
        if (A.w == 1.0 && abs(e-0.081)<0.019) return vec4(trimC,0.86);
        if (A.w == 2.0 && e < 0.05+0.055*floor(max(0.0,0.57-edge)/0.19)) return vec4(trimC,0.86);
        return vec4(mix(body,surface,0.22)*(e<0.042 ? 0.74 : 1.0),0.88);
    }
    float place = corner > 0.5 ? corner-1.0 : mod(B.z,10.0);
    if (place == 2.0 && SW < 3.6) place = 0.0;
    float style = floor(B.z/10.0), dw = min(SW*0.55,style == 2.0 ? 1.76 : 1.29);
    float left = place == 2.0 ? (SW-dw)*0.5 : place*(SW-dw);
    bool door = x >= left && x <= left+dw;
    float span = door ? dw : x < left ? left : SW-left-dw;
    float count = door ? 1.0 : max(1.0,floor(span/(B.x == 1.0 || B.w == 4.0 ? 2.0 : 3.0)+0.5));
    float w = max(0.01,span/count), u = mod(x-(door ? left : x<left ? 0.0 : left+dw),w)-0.5*w;
    float side = w*0.5-abs(u), aw = shut ? 0.0 : B.w;
    if (aw > 0.0 && (aw != 4.0 || !door)) {
        float fold = aw == 1.0 ? 2.73 : aw == 4.0 ? 2.29 : 2.44;
        float hem = fold-0.25-(aw == 1.0 || aw == 4.0 ? 0.092*abs(sin(x*8.6)) : 0.0);
        float roof = aw == 4.0 ? 2.37+0.49*sqrt(max(0.0,1.0-4.0*u*u/(w*w))) : 2.89;
        if (v>hem && v<roof) {
            vec3 cloth = PAINT[int(C.w)];
            if (aw <= 2.0 && fract(x/(aw == 1.0 ? 0.32 : 0.62))<0.5) cloth = cream;
            if (aw == 3.0) {
                float cap = min(0.17,(SW-0.22)/WORD_W0);
                bool pair = SW>4.5;
                float second = pair && x>SW*0.5 ? 1.0 : 0.0;
                float cx = SW*(pair ? 0.26+second*0.48 : 0.5);
                vec2 pos = vec2(x-cx,v-fold+0.125)/cap+vec2(mix(WORD_W0,WORD_W1,second),1.0)*0.5;
                cloth = mix(cloth,ink,word(second,pos,px/cap));
            }
            if (aw == 5.0 && v<hem+0.044) cloth = cream;
            return vec4(cloth*(v>fold ? 1.04 : 0.81),0.90);
        }
        if (v<hem && v>hem-0.17) tr = 0.35;
    }
    float sill = B.y == 4.0 ? 0.19 : B.y == 0.0 ? 0.74 : 0.54;
    float inset = A.x == 8.0 ? 0.047 : A.x == 0.0 ? 0.135 : 0.097;
    float s = side-inset, top = 2.78-v;
    if (B.x == 2.0) {
        float radius = min(w*0.34,0.58);
        top = radius-length(max(vec2(0.0),vec2(radius-s,radius-top)));
    }
    if (B.x == 6.0) top -= 0.13*floor(max(0.0,0.56-s)/0.18);
    if (s<0.0 || top<0.0 || v<0.095) {
        if (A.x == 0.0 && (abs(s+0.067)<0.014 || v<0.22 || v>2.82)) surface *= 0.68;
        if (A.x == 1.0 && abs(s+0.05)<0.017) surface = trimC;
        return vec4(surface,0.86);
    }
    if (!door && v<sill) {
        float e = min(s,min(sill-v,v-0.095));
        if (B.y == 0.0) {
            float q = fract((u/w+0.5)*max(1.0,floor(w/0.85)));
            e = min(e,min(q,1.0-q)*0.84);
            surface *= e<0.066 ? 1.0 : e<0.095 ? 0.56 : 0.88;
        } else if (B.y == 1.0) surface = facing(7.0,body,vec2(x,v),px);
        else if (B.y == 2.0 && mod(floor(x*7.0)+floor(v*7.0),2.0)<1.0) surface = trimC;
        else if (B.y == 3.0 && abs(e-0.063)<0.022) surface = trimC;
        else if (B.y == 5.0 && abs(v-0.31-0.088*sin(x*10.0))<0.053) surface = trimC;
        return vec4(v>sill-0.055 ? body*0.55 : surface,0.89);
    }
    vec3 glass = mix(vec3(0.32,0.36,0.44),vec3(0.67,0.75,0.80),smoothstep(0.8,2.8,v));
    if (v>2.245 && (door || B.x == 1.0 || B.x == 4.0 || B.x == 5.0)) {
        float y = v-2.29;
        if (y<0.0) return vec4(body,0.94);
        if (B.x == 1.0) {
            vec2 q = vec2(u/(w*0.5-inset),y/0.49);
            float r = length(q);
            if (r>1.0) return vec4(body,0.91);
            if (r<0.28 || r>0.92 || abs(sin(atan(max(q.y,0.0001),q.x)*9.0))*r<0.11) return vec4(trimC,0.95);
            glass = mix(glass,PAINT[5],0.48);
        } else if (B.x == 4.0) {
            float a = abs(mod(x,0.40)-0.20);
            bool wheat = a<0.013 || (a<0.11 && y>0.075 && y<0.37+a && fract((y-a*0.76)*10.0)<0.59);
            return vec4(wheat ? PAINT[16] : ink,0.92);
        } else if (B.x == 5.0) {
            float d = abs(fract(u*2.25)-0.5)+abs(y-0.245)*2.0;
            if (abs(d-0.5)<0.064) return vec4(body,0.95);
            if (d<0.5) glass = PAINT[5];
        }
        part = shut ? 2.0 : 1.0;
        return vec4(glass,0.84);
    }
    if (shut) {
        part = 2.0;
        if (C.y == 0.0) {
            float f = fract(u/0.24);
            return vec4(body*(abs(v-1.93)<0.06 || abs(v-0.94)<0.06 ? 0.68 : 1.0-0.36*fine*step(f,0.12)),0.85);
        }
        if (C.y == 1.0) return vec4(cream*(0.90+0.075*fine*cos(39.0*x))*(abs(v-1.0)<0.035 ? 0.65 : 1.0),0.83);
        if (C.y == 2.0) {
            float net = min(fract((u+v)*5.0),fract((u-v)*5.0));
            return vec4(mix(glass,ink,mix(0.34,step(net,0.19),fine)),0.89);
        }
        return vec4(mix(body,PAINT[11],0.65)*(1.0-0.23*fine*step(fract(v*8.0),0.18)),0.86);
    }
    if (door) {
        float pull = u-0.5*w+inset+0.13;
        if (style == 2.0) {
            if (abs(u)<0.041) return vec4(body,0.95);
            pull = abs(u)-0.125;
        }
        if (abs(pull)<0.027 && abs(v-1.13)<0.24) return vec4(PAINT[16],0.98);
        if (style == 3.0) {
            float r = length(vec2(u,v-1.56));
            if (r>0.30) return vec4(r<0.35 ? trimC : body,0.92);
        }
        if (v<(style == 1.0 ? 0.72 : 0.23)) return vec4(body*0.83,0.93);
        if (style != 3.0 && abs(v-1.04)<0.032) return vec4(trimC,0.94);
    } else {
        // A sliding service hatch with a projecting metal ledge.
        if (A.x == 5.0 && B.w == 3.0 && x<(x<left ? 0.0 : left+dw)+0.5*w && w>1.85) {
            if (abs(v-1.02)<0.06 || abs(v-1.94)<0.045 || u> -0.05) return vec4(trimC,0.96);
            if (v<1.02) return vec4(surface,0.88);
            if (v<1.94) {
                part = 1.0;
                return vec4(glass*0.52,0.94);
            }
        }
        if (B.x == 3.0 && v>1.68 && (abs(fract(u*2.0)-0.5)<0.043 || abs(v-2.20)<0.024 || v<1.73)) return vec4(body,0.94);
        if (C.z>0.0 && v>1.72) {
            float pitch = w/max(1.0,floor(w/1.04)), a = mod(u+0.5*w,pitch)-pitch*0.5;
            float y = v-(C.z == 3.0 ? 1.98+0.12*cos(floor((u+w*0.5)/pitch)*3.14) : 1.98);
            if (C.z == 2.0 && y>0.0 && y<0.16 && abs(a)<0.185-0.84*y) return vec4(ink,0.93);
            if (length(vec2(a,y))<0.112) { part = 3.0; return vec4(vec3(1.0,0.97,0.77),0.99); }
            if (abs(a)<0.012 && y>0.0) return vec4(ink,0.81);
        }
        vec4 goods = baked(C.x,u,v-max(sill,0.79),sh,mix(body,PAINT[13],0.48),fine);
        if (goods.a>0.0) return goods;
    }
    part = 1.0;
    return vec4(glass,0.89);
}

// ---- Galleries. GA_JOIN: body, lining, head (0 sheet, 1 moulded, 2 arch, 3 slats,
// 4 steel grid, 5 carriage), door side (2 centre). All joinery flush with the wall.
// GA_HANG: arrangement, preferred spacing in metres, height of centre, sill.
// GA_WORK: composition, palette, surround (bare, ink, gilt, mount), height in metres.
// Arrangements: 0 canvas, 1 salon, 2 print rack, 3 plinths, 4 photographs, 5 neon,
// 6 frame samples, 7 floor piece, 8 mixed. The sheet gives the names in this order.
const vec4 GA_JOIN[16] = vec4[16](
    vec4(10,15,0,1), vec4(0,16,1,2), vec4(2,14,1,0), vec4(12,4,0,0),
    vec4(4,11,0,1), vec4(24,7,0,0), vec4(13,16,3,1), vec4(1,16,2,2),
    vec4(21,16,5,2), vec4(14,4,3,0), vec4(2,10,0,1), vec4(7,24,2,2),
    vec4(25,4,0,1), vec4(15,4,4,0), vec4(8,3,1,2), vec4(18,10,0,1));
const vec4 GA_HANG[16] = vec4[16](
    vec4(0,10,1.56,0.12), vec4(1,1.30,1.56,0.58), vec4(2,1.20,1.89,0.46), vec4(3,1.85,1.40,0.13),
    vec4(4,1.24,1.63,0.20), vec4(5,9,1.50,0.14), vec4(6,3.8,1.57,0.43), vec4(0,2.7,1.58,0.54),
    vec4(3,2.5,1.32,0.35), vec4(7,10,1.42,0.10), vec4(0,10,1.64,0.31), vec4(0,2.2,1.50,0.46),
    vec4(0,1.8,1.54,0.18), vec4(3,2.1,1.42,0.18), vec4(8,1.78,1.42,0.48), vec4(7,10,1.4,0.16));
const vec4 GA_WORK[16] = vec4[16](
    vec4(0,0,0,1.02), vec4(1,2,2,0.78), vec4(2,3,3,0.87), vec4(0,0,0,0.78),
    vec4(2,4,3,0.78), vec4(0,0,0,1.32), vec4(3,1,2,1.40), vec4(1,2,2,1.30),
    vec4(1,1,0,0.72), vec4(2,2,0,1.96), vec4(4,1,1,0.65), vec4(3,0,1,1.48),
    vec4(5,3,0,1.50), vec4(0,1,0,0.76), vec4(1,2,1,1.18), vec4(3,3,0,2.1));
const float GA_PICK[108] = float[108](
    0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 14.0,
    1.0, 2.0, 3.0, 4.0, 6.0, 7.0, 8.0, 0.0, 10.0, 11.0, 13.0, 14.0,
    1.0, 0.0, 2.0, 3.0, 4.0, 6.0, 7.0, 8.0, 9.0, 10.0, 12.0, 15.0,
    0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 10.0, 11.0, 13.0, 14.0,
    1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 11.0, 13.0, 15.0,
    0.0, 2.0, 3.0, 4.0, 5.0, 6.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0,
    0.0, 2.0, 3.0, 4.0, 5.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0,
    0.0, 3.0, 4.0, 5.0, 6.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0,
    0.0, 1.0, 3.0, 4.0, 5.0, 8.0, 9.0, 10.0, 11.0, 12.0, 14.0, 15.0);

// A picture in its own coordinates (-1..1). Three pigments and a ground. Vary the
// horizon, the placement of the masses and the order of the colours along a wall.
vec3 washes(vec2 p, float motif, float palette, float seed) {
    vec3 dark = vec3(0.10,0.17,0.26), paper = vec3(1.0,0.90,0.68);
    vec3 a = vec3(0.85,0.21,0.14), b = vec3(0.12,0.43,0.49), c = vec3(1.0,0.66,0.16);
    if (palette == 1.0) { a = vec3(0.14,0.35,0.61); b = vec3(0.44,0.72,0.73); c = vec3(1.0,0.44,0.18); }
    if (palette == 2.0) { a = vec3(0.20,0.34,0.23); b = vec3(0.55,0.69,0.72); c = vec3(0.85,0.48,0.16); }
    if (palette == 3.0) { a = PAINT[24]; b = PAINT[18]; c = PAINT[6]; }
    if (palette == 4.0) { a = PAINT[15]; b = vec3(0.74); c = vec3(0.51); paper = PAINT[10]; }
    float t = fract(seed*0.38197), x = p.x * (mod(seed,2.0)==0.0 ? 1.0 : -1.0), y = p.y;
    float drift = (t-0.5)*0.65;
    if (motif == 0.0) {                 // washes laid down with a wide, dry brush
        float u = x-0.28*y+drift, v = y+0.14*x;
        vec3 col = v < -0.28 ? b : paper;
        if (length(vec2(x-0.46,y-0.38)*vec2(1.65,1.0)) < 0.42) col = c;
        if (abs(u+0.24) < 0.26+0.06*sin(y*11.0) && v < 0.77) col = a;
        if (abs(v+0.18+0.13*sin(3.0*u)) < 0.10+0.06*x && abs(u)<0.84) col = dark;
        return col;
    }
    if (motif == 1.0) {                 // trees, a bank, and a patch of open sky
        float hill = y+0.15*sin(3.4*x+seed)+drift*0.5;
        vec3 col = mix(paper,b,smoothstep(0.05,0.84,y));
        if (hill<0.08) col = c;
        if (y < -0.42+0.16*x) col = a;
        if (length(vec2((x+0.49-drift)*2.1,y-0.14)) < 0.57 || length(vec2((x+0.18-drift)*3.2,y)) < 0.38) col = dark;
        return col;
    }
    if (motif == 2.0) {                 // rooflines on a pale sky
        float h = fract(floor(x*2.7+drift)*0.61+t);
        if (y < -0.50+0.16*x) return dark;
        if (y < -0.27+0.84*h) return h<0.42 ? c : a;
        return length(vec2(x-drift,y-0.50)) < 0.24 ? paper : b;
    }
    if (motif == 3.0) {                 // a jug and fruit
        vec3 col = y < -0.31 ? paper : b;
        float u = x-0.19-drift;
        if (length(vec2(u,y+0.14))<0.47 || (abs(u)<0.19 && y>0.0 && y<0.72)) col = u>0.18 ? dark : a;
        if (length(vec2(x+0.38,y+0.44)) < 0.26) col = c;
        return col;
    }
    if (motif == 4.0) {                 // a long horizon broken by a headland
        if (y < -0.34+0.15*x) return a;
        if (y < -0.09 && x < 0.22-y) return dark;
        if (length(vec2(2.4*(x-0.38-drift),y-0.32)) < 0.28) return c;
        return y < 0.03 ? paper : b;
    }
    float r = fract((x+0.24*y)*1.12+t);
    return r<0.15 ? dark : r<0.54 ? (t<0.5 ? c : b) : r<0.72 ? paper : a;
}

// Sculptures stand on the floor or on a two-faced plinth. The dark edge and the
// light plane are part of the drawing, so the modelling survives at street scale.
vec3 carving(vec3 room, vec2 p, float base, float height, float form, float material) {
    float w = 0.43*height, x = p.x/w, y = (p.y-base)/height;
    if (abs(x)<1.02 && y<0.0 && p.y>0.32) {
        vec3 stone = material==1.0 ? PAINT[15] : PAINT[10];
        return stone * (x>0.56 ? 0.68 : y> -0.055 ? 0.78 : 0.94);
    }
    if (y<0.0 || y>=1.0) return room;
    vec3 clay = material==0.0 ? vec3(0.18,0.34,0.30) : material==1.0 ? vec3(0.91,0.75,0.54)
              : material==2.0 ? vec3(0.87,0.17,0.09) : vec3(0.96,0.60,0.11);
    float d, plane;
    if (form==0.0) {                    // pierced, off-centre ring
        vec2 q = vec2(x,2.0*y-1.0);
        d = max(length(q)-1.0,0.57-length(q-vec2(0.13,0.08)));
        plane = q.y-q.x;
    } else if (form==1.0) {             // three balanced pebbles
        float row = floor(y*3.0);
        vec2 q = vec2((x+0.21*(row-1.0))/(0.93-0.18*row),fract(y*3.0)*1.86-0.93);
        d = length(q)-1.0;
        plane = q.y-q.x;
    } else if (form==2.0) {             // folded, leaning slab
        float u = x-0.73*y+0.39;
        d = max(abs(u)-0.58, y-0.92+0.12*x);
        plane = u+0.46*y<0.27 ? 0.38 : -0.65;
    } else {                            // turned column
        float twist = sin(y*7.7);
        d = abs(x-0.25*twist)-0.42-0.24*abs(twist);
        plane = x < -0.38*twist ? 0.48 : -0.65;
    }
    if (d>0.0) return room;
    return d > -0.065 ? PAINT[4] : clay*(plane < -0.16 ? 0.56 : 1.0) + max(plane,0.0)*0.22;
}

vec3 exhibit(vec3 room, vec2 p, float span, vec4 hang, vec4 work, float seed, float index) {
    float mode = hang.x, v = p.y, u = p.x, h = work.w, centre = hang.z;
    vec3 ink = PAINT[4], brass = PAINT[16];
    if (mode==3.0 || mode==7.0 || (mode==8.0 && mod(index,2.0)==1.0)) {
        float form = mode==8.0 ? mod(floor(index*0.5),4.0) : mod(work.x+index,4.0);
        float base = mode==7.0 ? 0.34 : 1.32;
        return carving(room,p,base,mode==8.0 ? 0.75 : h,form,mode==8.0 ? 0.0 : work.y);
    }
    if (mode==5.0) {
        float x = u/2.4;
        float d = abs(v-centre-0.45*sin(x*5.2+seed*0.4)-0.21*x);
        if (abs(x)>1.0) return room;
        return d<0.039 ? vec3(1.0,0.92,0.73) : mix(room,vec3(1.0,0.12,0.26),0.84*(1.0-smoothstep(0.02,0.25,d)));
    }
    // Set the picture size once. The spacing between works can vary with the glass.
    float width = min(1.50,min(hang.y*0.78,h*(work.x==4.0 ? 3.3 : work.x==0.0 ? 1.84 : work.x==5.0 ? 0.65 : 1.21)));
    if (mode==4.0 || mode==2.0) {
        // Vary the silhouettes in a series of photographs or mounted prints.
        work.x = mod(index,3.0)==1.0 ? 1.0 : mod(index,3.0)==2.0 ? 4.0 : 2.0;
    }
    if (mode==8.0 && index>=2.0) work.y = 1.0;
    if (work.x==3.0 && mode!=1.0) work.y = mod(work.y+index,4.0);
    if (mode==1.0) {
        float row = step(centre,v);
        seed += row*3.0;
        centre += (row-0.5)*0.88;
        h *= 0.78+0.22*mod(seed,2.0);
        width *= 0.85+0.15*mod(seed,2.0);
        work.x = mod(seed,4.0);
        work.y = mod(seed,3.0);
    } else if (mode==2.0 && v<1.38) {
        float w = 0.55, rack = max(1.0,floor(span/w+0.5));
        seed += floor(u/w+rack*0.5)+5.0;
        u = mod(u+0.5*rack*w,w)-w*0.5+(v-0.88)*0.12;
        if (v<0.84 && v>0.52) return v>0.775 ? brass : PAINT[13];
        centre = 0.94+mod(seed,3.0)*0.065;
        width = 0.88*w; h = 0.63; work.y = mod(seed,4.0);
    } else if (mode==6.0) {             // mitred corners in two tall fans
        float f = abs(u)/hang.y;
        if (f>0.22) {
            float y = v-1.54+abs(f-0.347)*2.5;
            if (f<0.446 && abs(y)<0.82) {
                float strip = mod(y+0.84,0.42);
                if (strip<0.09) return ink;
                if (strip<0.18) return brass;
                if (strip<0.31) return PAINT[13];
            }
            return room;
        }
        width = min(width,hang.y*0.39);
    }
    vec2 halfSize = vec2(width,h)*0.5;
    vec2 q = vec2(u,v-centre);
    float edge = min(halfSize.x-abs(q.x),halfSize.y-abs(q.y));
    if (edge<0.0) {
        vec2 shadow = halfSize-abs(q+vec2(-0.049,0.066));
        return min(shadow.x,shadow.y)>0.0 ? room*0.66 : room;
    }
    float rim = min(min(width,h)*0.18,work.z==2.0 ? 0.115 : work.z==3.0 ? 0.16 : work.z==1.0 ? 0.053 : 0.0);
    if (edge<rim) {
        if (work.z==3.0) return edge<0.035 ? ink : PAINT[10];
        if (work.z==2.0 && edge>0.018) return brass * (edge<rim*0.6 ? 1.06 : 0.66);
        return ink;
    }
    return washes(q/(halfSize-rim),work.x,work.y,seed);
}

// x runs along the entire shop, irrespective of how many building bays it took.
// A narrow frontage loses exhibits first, then the jambs may hide their edges.
vec3 gallery(int design, float sh, float x, float width, float v, float px, float corner, bool shut,
             out bool pane, out float light) {
    vec4 joinery = GA_JOIN[design], hang = GA_HANG[design], work = GA_WORK[design];
    vec3 body = PAINT[int(joinery.x)], lining = PAINT[int(joinery.y)], ink = PAINT[4];
    float head = joinery.z, edge = min(x,width-x);
    pane = false; light = 0.0;
    if (v>2.89) {
        float e = min(edge,0.33-abs(v-3.23));
        if (head==1.0 || head==2.0 || head==5.0) {
            if (abs(e-0.069)<0.019) return lining;
            if (e<0.042) return body*0.68;
        }
        return e<0.025 ? body*0.74 : body;
    }
    float side = corner>0.5 ? corner-1.0 : joinery.w;
    if (side==2.0 && width<4.5) side = 0.0;
    float dw = min(width*0.40,head==5.0 ? 1.86 : head==0.0 ? 1.03 : 1.19);
    float left = side==2.0 ? (width-dw)*0.5 : side*(width-dw);
    bool door = x>=left && x<left+dw;
    float start = door ? left : x<left ? 0.0 : left+dw;
    float span = door ? dw : x<left ? left : width-start;
    float count = door ? 1.0 : max(1.0,floor(span/hang.y+0.5));
    float w = span/count, i = min(count-1.0,floor((x-start)/w));
    float u = x-start-w*(i+0.5), index = i + (side==2.0 && x>left+dw ? count : 0.0);
    float post = head==0.0 ? 0.046 : head==4.0 ? 0.055 : 0.115;
    float jamb = head==0.0 || head==3.0 ? min(x-start,span-x+start) : w*0.5-abs(u);
    float sill = door ? 0.05 : hang.w, top = 2.85;
    if (head==2.0 || head==5.0) {
        float radius = min(w*0.5,head==5.0 ? 0.81 : 0.48);
        float a = max(0.0,radius-jamb);
        top -= radius-sqrt(max(0.0,radius*radius-a*a));
    }
    float e = min(min(jamb-post,top-v-0.035),v-sill);
    if (e<0.0) {
        if (e> -0.035) return ink;
        if (head==3.0) return facing(7.0,body,vec2(x,v),px);
        if (head!=0.0 && abs(e+0.067)<0.014) return lining;
        if (v<sill && v>0.0 && sill>0.30) {
            float panel = min(min(v,sill-v),w*0.5-abs(u));
            if (abs(panel-0.109)<0.022) return body*0.57;
            if (panel>0.13) return body*0.85;
        }
        return v<0.06 ? body*0.52 : body;
    }
    pane = true;
    if (head==4.0 || head==5.0 || head==1.0) {
        float rail = head==5.0 ? 2.14 : 2.43;
        if (abs(v-rail)<0.036) return body;
        if (v>rail) {
            float bars = max(2.0,floor(w/0.43));
            float bar = head==5.0 ? fract(atan(u,v-rail)*2.34+0.5) : fract((u/w+0.5)*bars);
            return abs(bar-0.50)>0.443 ? body : vec3(0.47,0.56,0.63);
        }
    }
    if (door) {
        float leaf = head==5.0 ? abs(u)-0.25*w : u;
        if (head==5.0 && abs(u)<0.056) return body;
        if (abs(leaf+0.29*(head==5.0 ? w*0.5 : w))<0.034 && abs(v-1.13)<0.36) return lining;
        if (abs(v-0.84)<0.035 || abs(v-2.21)<0.038) return body;
        if (head==2.0 && v<0.84) {
            float panel = min(w*0.5-abs(u),min(v,0.84-v));
            return abs(panel-0.21)<0.018 ? lining : body*0.87;
        }
        if (head!=0.0 && v<0.36) return body*0.8;
        // A small sheet of opening times, with the slip turned over when closed.
        if (abs(u-0.15)<0.111 && abs(v-1.54)<0.146) {
            if (shut) return PAINT[6];
            return abs(v-1.59)<0.022 ? ink : PAINT[3];
        }
        light = 0.25;
        return mix(vec3(0.29,0.36,0.46),vec3(0.68,0.72,0.73),0.18+v*0.16+0.17*step(u,0.1*v-0.27));
    }

    float seed = sh+index;
    vec3 wall = hang.x==5.0 ? vec3(0.24,0.14,0.26) : design==7 ? vec3(0.64,0.46,0.36)
              : design==13 ? vec3(0.48,0.52,0.56) : vec3(0.975,0.942,0.86);
    float spot = 1.0-smoothstep(0.19,1.0,length(vec2(u/min(w*0.53,2.72), (v-hang.z)*0.61)));
    light = shut ? 0.07 : 0.13+0.87*spot;
    bool tube = hang.x==5.0;
    if (tube && !shut) light = 1.0;
    vec3 room = wall*(0.84+0.16*spot);
    if (v<0.39) room = v>0.34 ? ink : vec3(0.57,0.51,0.45);
    float lamp = abs(u-0.065);
    if (!tube && v>=2.77 && lamp<0.028) return ink;
    if (!tube && v>2.56 && lamp<0.111 && v<2.77) {
        if (v>2.62 || shut) return ink;
        light = 1.0;
        return vec3(1.0,0.91,0.61);
    }
    vec3 c = exhibit(room,vec2(u,v),w,hang,work,seed,index);
    // A card at the foot of the work, pinned to the back wall.
    if (w>2.65 && !tube && hang.x!=6.0 && abs(u-w*0.35)<0.092 && abs(v-0.62)<0.046)
        c = v<0.60 ? PAINT[15] : PAINT[10];
    // Sky in the glass. A few old dealers pull a fine diamond grille across the works.
    float flash = fract((x-0.37*v)*0.43);
    c = mix(c,vec3(0.72,0.81,0.90),flash<0.095 ? 0.19 : 0.045);
    if (shut) {
        c = mix(c*0.60,vec3(0.37,0.45,0.58),tube ? 0.84 : 0.30);
        if (design==1 || design==2 || design==7 || design==6) {
            vec2 grid = abs(fract(vec2(x+v,x-v)/0.31)-0.5);
            c = mix(c,ink,0.64*step(min(grid.x,grid.y),0.065)*(1.0-smoothstep(0.025,0.075,px)));
        }
    }
    return c;
}

${tradeShader}

// ---- A street door of the old town, drawn on the wall. p: metres from the axis of the opening and above the
// pavement. S: half the width of the opening, its height at the crown, its head (0 a flat lintel, 1 a segment,
// 2 a round arch), its surround (0 a plain band, 1 channelled stone with a keystone, 2 a band under a cornice,
// 3 a cornice and a low pediment). L: the paint (gatePaint), the leaves (0 plain fields, 1 fields under nail
// heads, 2 fan grilles low in the leaves, 3 tall fields with round heads, 4 planks on strap hinges, 5 an iron
// grille with the vault seen through it, 6 none: the vault), what fills the head (0 the leaves go up into it,
// 1 a wooden tympanum, 2 glass behind a square lattice, 3 glass behind an iron fan, 4 nothing: the vault), and
// the extras added together: 1 wheel guards of stone, 2 iron hoops in their place, 4 a knocker, 8 brass kick
// plates, 16 two round spy lights, 32 a wicket cut in the right leaf, 64 a plain cartouche over the crown,
// 128 the gate stands open onto a passage the export cut (its leaves are drawn folded back on the passage's
// walls, gateLeaf, and the opening is the vault's shadow). An opening under 1.5 m wide has one leaf. Nothing on it is lettered, and a carved figure is a plain
// swelling of the stone. part: 0 not the door's, 1 its stone, 2 its leaves, 3 glass, 4 iron before glass.
const vec3 GATE_VAULT = vec3(0.360, 0.370, 0.440);   // the shadow under a vault, seen past an open gate or through a grille
vec3 gatePaint(float k) {
    return k < 0.5 ? vec3(0.300, 0.450, 0.380) : k < 1.5 ? vec3(0.340, 0.520, 0.370) : k < 2.5 ? vec3(0.270, 0.350, 0.560)
         : k < 3.5 ? vec3(0.300, 0.500, 0.780) : k < 4.5 ? vec3(0.560, 0.280, 0.310) : k < 5.5 ? vec3(0.740, 0.280, 0.250)
         : k < 6.5 ? vec3(0.780, 0.620, 0.410) : k < 7.5 ? vec3(0.480, 0.360, 0.280) : k < 8.5 ? vec3(0.500, 0.590, 0.540)
         : k < 9.5 ? vec3(0.230, 0.310, 0.290) : k < 10.5 ? vec3(0.560, 0.580, 0.620) : k < 11.5 ? vec3(0.810, 0.770, 0.690)
         : k < 12.5 ? vec3(0.240, 0.460, 0.490) : k < 13.5 ? vec3(0.440, 0.500, 0.580) : k < 14.5 ? vec3(0.740, 0.540, 0.320) : vec3(0.220, 0.260, 0.370);
}
bool gateBit(float f, float b) { return mod(floor(f / b), 2.0) > 0.5; }
// how wide the stone round the opening is: a plain band, channelled jambs, a moulded frame; a gate that stands open has
// only the vault's shadow inside it to set it off, and takes a band wide enough to read from across the street
float gateSw(float sur, float ex) { float sw = sur < 0.5 ? 0.16 : sur < 1.5 ? 0.30 : 0.22; return gateBit(ex, 128.0) ? max(sw + 0.14, 0.36) : sw; }
float gateSpring(float hw, float H, float head) { return head < 0.5 ? H : head < 1.5 ? H - 0.36 * hw : H - hw; }
// how far outside the opening (negative: inside it)
float gateDist(vec2 p, float hw, float H, float head) {
    float ax = abs(p.x), spring = gateSpring(hw, H, head);
    if (p.y <= spring) return ax - hw;
    if (head < 0.5) return max(ax - hw, p.y - H);
    if (head > 1.5) return length(vec2(ax, p.y - spring)) - hw;
    float r = H - spring, R = (hw * hw + r * r) / (2.0 * r);
    return max(ax - hw, length(vec2(ax, p.y - (H - R))) - R);
}
// inside a field of a leaf: how far from its edge (negative: outside)
float gateField(vec2 q, vec2 lo, vec2 hi) { return min(min(q.x - lo.x, hi.x - q.x), min(q.y - lo.y, hi.y - q.y)); }
vec3 gatePart(vec2 p, vec4 S, vec4 L, float px, out float part, out float tr) {
    float hw = S.x, H = S.y, head = S.z, sur = S.w, ax = abs(p.x), ex = L.w;
    float fine = 1.0 - smoothstep(0.02, 0.07, px), mid = 1.0 - smoothstep(0.06, 0.20, px);
    // the frame of a gate that stands open onto a passage has only the vault's shadow inside it to set it off: its stone
    // takes a deeper wash and a firmer line, so that the mouth reads from across the street (a shut door keeps the pale one)
    bool isOpen = gateBit(ex, 128.0);
    vec3 stone = isOpen ? vec3(0.700, 0.668, 0.600) : vec3(0.935, 0.910, 0.845), paint = gatePaint(L.x), iron = vec3(0.240, 0.260, 0.310);
    float ink = isOpen ? 0.80 : 0.32;
    vec3 col = stone;
    part = 0.0; tr = 0.0;
    float d = gateDist(p, hw, H, head), spring = gateSpring(hw, H, head);
    float sw = gateSw(sur, ex);
    bool single = hw < 0.75;
    // what keeps a wheel off the jamb: a rounded stone, or an iron hoop
    if (!single && (gateBit(ex, 1.0) || gateBit(ex, 2.0)) && p.y < 0.62) {
        vec2 q = vec2(ax - hw + 0.03, p.y);
        if (gateBit(ex, 2.0)) {
            if (abs(length(q) - 0.27) < 0.030) { part = 2.0; return iron; }
        } else {
            float e = length(vec2(q.x / 0.21, q.y / 0.52));
            if (e < 1.0) { part = 1.0; tr = e > 0.80 ? 0.50 * mid : 0.10; return stone * 0.90; }
        }
    }
    if (d > 0.0) {
        if (p.y < H + 1.2 && gateBit(ex, 64.0)) {                // a cartouche: a plain swelling over the crown
            float e = length(vec2(p.x / 0.36, (p.y - H - sw * 0.5 - 0.12) / 0.25));
            if (e < 1.0) { part = 1.0; tr = e > 0.80 ? 0.40 * mid : 0.0; return stone; }
        }
        if (d < sw) {
            part = 1.0;
            if (d < (isOpen ? 0.04 : 0.025) || d > sw - (isOpen ? 0.045 : 0.03)) tr = ink * mid;
            if (sur > 0.5 && sur < 1.5) {                        // channelled: courses on the jambs, voussoirs round the head
                float joint = p.y <= spring ? fract(p.y / 0.40) : head < 0.5 ? fract(p.x / 0.40 + 0.5)
                            : fract(atan(p.y - (head > 1.5 ? spring : H - (hw * hw + (H - spring) * (H - spring)) / (2.0 * (H - spring))), p.x) * 9.0 / 3.14159 + 0.5);
                if (joint < 0.07) tr = max(tr, 0.30 * mid);
                if (ax < 0.13 + 0.25 * d && p.y > spring) { tr = abs(ax - 0.13 - 0.25 * d) < 0.02 ? 0.40 * mid : 0.0; col = isOpen ? stone * 1.04 : vec3(0.965, 0.945, 0.890); }   // the keystone
            }
            return col;
        }
        if (sur > 1.5) {
            float yy = p.y - H - sw, span = hw + sw + 0.14;
            if (yy >= 0.0 && yy < 0.13 && ax < span) { part = 1.0; tr = yy < 0.035 ? 0.45 * mid : 0.0; return stone; }                 // the cornice
            if (sur > 2.5 && yy >= 0.13 && yy - 0.13 < 0.46 * (1.0 - ax / span)) {                                                  // the pediment
                part = 1.0; tr = 0.46 * (1.0 - ax / span) - yy + 0.13 < 0.05 ? 0.40 * mid : 0.0; return stone;
            }
        }
        if (sur > 0.5 && sur < 1.5 && ax < 0.13 + 0.25 * d && d < sw + 0.12 && p.y > spring) { part = 1.0; tr = d > sw + 0.09 ? 0.40 * mid : 0.0; return isOpen ? stone * 1.04 : vec3(0.965, 0.945, 0.890); }
        return col;
    }
    if (d > -0.06) { part = 1.0; tr = 0.55; return stone * 0.86; }                         // the reveal, in its own shadow
    float fill = L.z, pat = L.y;
    float rail = fill < 0.5 ? 1000.0 : head < 0.5 ? H - 0.62 : spring;                    // where the leaves stop under what fills the head
    if (p.y > rail + 0.055) {
        vec2 c = vec2(p.x, p.y - rail);
        float r = length(c);
        if (fill > 3.5) { part = 2.0; return GATE_VAULT; }      // nothing fills the head: the vault shows in it
        if (fill < 1.5) {                                        // a tympanum of wood: a frame, a field, the rays of a fan under a round head
            part = 2.0; col = paint * 0.96;
            if (abs(d + 0.20) < 0.018) tr = 0.40 * fine;
            if (head > 0.5 && d < -0.20 && abs(fract(atan(c.y, c.x) * 7.0 / 3.14159) - 0.5) * 3.14159 / 7.0 * r < 0.014) tr = 0.30 * fine;
            return col;
        }
        bool bar = fill < 2.5 ? (abs(fract(p.x / 0.24) - 0.5) > 0.44 || abs(fract(c.y / 0.24) - 0.5) > 0.44)
                 : (head > 0.5 ? abs(fract(atan(c.y, c.x) * 8.0 / 3.14159) - 0.5) * 3.14159 / 8.0 * r < 0.020 || abs(r - 0.48 * hw) < 0.020 || r < 0.13 * hw
                               : abs(fract(p.x / 0.20) - 0.5) > 0.42 || abs(c.y - 0.31) < 0.020);
        if (d > -0.10) { part = 2.0; return paint * 0.90; }      // its frame
        if (bar && px < 0.10) { part = 4.0; return iron; }
        part = 3.0;
        return vec3(0.560, 0.630, 0.730);
    }
    part = 2.0; col = paint;
    if (fill > 0.5 && p.y > rail - 0.055) { tr = abs(p.y - rail) > 0.040 ? 0.40 * mid : 0.0; return paint * 0.92; }     // the rail under the head
    float top = min(rail - 0.055, fill < 0.5 ? spring : 1000.0);
    // a leaf's own coordinates: from its hanging edge (two leaves: from the middle of the door), and its width
    float lw = single ? 2.0 * hw - 0.12 : hw - 0.06;
    vec2 q = vec2(single ? p.x + hw - 0.06 : ax, p.y);
    if (pat > 5.5) return GATE_VAULT;                            // no leaves to be seen: the vault
    if (pat > 4.5) {                                             // a grille: upright bars with spear heads, two rails, the vault behind
        float gt = min(top, H), bx = abs(fract(q.x / 0.13) - 0.5) * 0.13;
        bool bar = bx < 0.016 + 0.040 * clamp((p.y - gt + 0.20) / 0.20, 0.0, 1.0) * (1.0 - clamp((p.y - gt + 0.06) / 0.10, 0.0, 1.0)) * step(gt - 0.20, p.y);
        bool rails = abs(p.y - 0.16) < 0.030 || abs(p.y - gt + 0.30) < 0.030 || (!single && ax < 0.030) || q.x > lw - 0.03;
        if ((bar && p.y < gt) || rails) { part = 4.0; return paint; }
        return GATE_VAULT;
    }
    if (!single && ax < 0.011) { tr = 0.60 * mid; return paint * 0.80; }                    // where the two leaves meet
    if (p.y < 0.035) { tr = 0.5; return paint * 0.80; }                                    // the sill
    if (gateBit(ex, 8.0) && p.y < 0.27) { tr = p.y > 0.25 ? 0.35 * mid : 0.0; return vec3(0.800, 0.700, 0.440); }   // a kick plate of brass
    if (gateBit(ex, 4.0)) {                                      // a knocker, on the right leaf
        float kr = length(p - vec2(single ? hw - 0.26 : 0.21, 1.20));
        if (abs(kr - 0.058) < 0.016 || kr < 0.020) return iron;
    }
    if (gateBit(ex, 16.0)) {                                     // two round spy lights behind crossed bars
        vec2 sc = vec2(ax - lw * 0.52, p.y - (min(top, H) - 0.50));
        float sr = length(sc);
        if (sr < 0.115) { part = sr > 0.090 || min(abs(sc.x), abs(sc.y)) < 0.012 ? 4.0 : 3.0; return part > 3.5 ? iron : vec3(0.560, 0.630, 0.730); }
    }
    if (gateBit(ex, 32.0) && !single && p.x > 0.0) {            // the wicket, cut in the right leaf
        float f = gateField(p, vec2(0.14, 0.11), vec2(min(lw - 0.07, 0.98), 2.05));
        if (abs(f) < 0.012) tr = 0.50 * fine;
    }
    if (pat > 3.5) {                                             // planks, on two strap hinges
        if (abs(fract(q.x / 0.17) - 0.5) > 0.45) tr = max(tr, 0.32 * fine);
        if ((abs(p.y - 0.55) < 0.035 || abs(p.y - min(top, H) + 0.55) < 0.035) && q.x > lw * 0.30) return iron;
        return col;
    }
    // a kick board, a tall field, a small field over it
    float x0 = 0.12, x1 = lw - 0.10, tall = min(top, H) - 0.14;
    bool three = tall > 2.75;
    float f = gateField(q, vec2(x0, 0.12), vec2(x1, 0.62));
    float t1 = three ? tall - 0.66 : tall;
    float f2 = gateField(q, vec2(x0, 0.76), vec2(x1, t1));
    if (pat > 2.5 && pat < 3.5) {                                // its head round
        float R = 0.5 * (x1 - x0);
        if (q.y > t1 - R) f2 = min(f2, R - length(vec2(q.x - 0.5 * (x0 + x1), q.y - t1 + R)));
    }
    f = max(f, f2);
    if (three) f = max(f, gateField(q, vec2(x0, tall - 0.52), vec2(x1, tall)));
    if (fill < 0.5 && head > 0.5 && p.y > spring) f = max(f, min(-d - 0.20, min(q.x - x0, p.y - spring - 0.10)));   // and a field in the head itself
    if (f > 0.0) {
        col = paint * 1.05;
        if (f < 0.022) tr = 0.42 * fine;                         // the moulding round a field
        else if (f > 0.060 && f < 0.074) tr = 0.20 * fine;
        if (pat > 1.5 && pat < 2.5 && q.y < 1.42 && q.y > 0.76) {                         // a quarter fan of iron in the low outer corner of the tall field
            vec2 g = vec2(x1 - q.x, q.y - 0.76);
            float gr = length(g);
            if (gr < 0.56) {
                bool spoke = abs(fract(atan(g.y, g.x) * 5.0 / 1.5708) - 0.5) * 1.5708 / 5.0 * gr < 0.016 || gr > 0.535 || gr < 0.07;
                tr = 0.0;
                return spoke ? iron : vec3(0.330, 0.360, 0.420);
            }
        }
    }
    if (pat > 0.5 && pat < 1.5 && q.x > 0.05 && q.x < lw - 0.03 && p.y > 0.08 && px < 0.045) {   // nail heads, row on row
        vec2 g = (fract(vec2(q.x, p.y) / 0.135) - 0.5) * 0.135;
        if (length(g) < 0.019) return paint * 0.50;
    }
    return col;
}
// How high what gatePart draws reaches at dx metres from the door's axis, with a margin m round it (-1: nothing there).
// The ring of the surround follows the head; channelled voussoirs end in a keystone; a cornice runs a little wider
// than the ring, a pediment rises over it to a point; a cartouche swells over the crown.
float gateTop(float dx, vec4 S, float ex, float m) {
    float hw = S.x, H = S.y, head = S.z, sur = S.w;
    float sw = gateSw(sur, ex), spring = gateSpring(hw, H, head);
    float x = max(dx - m, 0.0), t = -1.0;
    if (x < hw + sw) {
        float ring = H + sw;
        if (head > 1.5) ring = spring + sqrt(max((hw + sw) * (hw + sw) - x * x, 0.0));
        else if (head > 0.5) { float r = H - spring, R = (hw * hw + r * r) / (2.0 * r); ring = H - R + sqrt(max((R + sw) * (R + sw) - x * x, 0.0)); }
        t = max(spring, ring);
    }
    if (sur > 0.5 && sur < 1.5 && x < 0.13 + 0.25 * (sw + 0.12)) t = max(t, H + sw + 0.12);   // the keystone
    float span = hw + sw + 0.14;
    if (sur > 1.5 && x < span) t = max(t, H + sw + 0.13 + (sur > 2.5 ? 0.46 * (1.0 - x / span) : 0.0));
    if (gateBit(ex, 64.0) && x < 0.36) t = max(t, H + sw * 0.5 + 0.37);
    if (hw >= 0.75 && (gateBit(ex, 1.0) || gateBit(ex, 2.0)) && x < hw + 0.27) t = max(t, 0.62);   // the wheel guards
    return t < 0.0 ? -1.0 : t + m;
}
// The door set into the wall's own account of itself. True where the wall is the door's.
bool gateDraw(vec2 p, vec4 S, vec4 L, float px, inout float opening, inout vec3 openCol, inout float trim, inout vec3 deco,
              inout float decoLean, inout float lean, inout bool unlit, inout float over) {
    float part, tr;
    vec3 c = gatePart(p, S, L, px, part, tr);
    if (part < 0.5) return false;
    if (part > 1.5 && gateBit(L.w, 128.0)) { c = GATE_VAULT; part = 2.0; tr = 0.0; }   // a gate that stands open: what is left of the opening is the vault's shadow
    trim = tr; over = 0.0;
    if (part < 1.5) { opening = 0.0; deco = c; decoLean = 0.86; }
    else if (part < 2.5 || part > 3.5) { opening = 2.0; openCol = c; lean = 0.90; unlit = true; over = part > 3.5 ? 1.0 : 0.0; }
    else { opening = 1.0; openCol = c; lean = 0.80; unlit = false; }
    return true;
}
// The door a house has by rule: a coach door where the bay is wide enough, a stair door where it is not; of the old
// town before 1850 (an arch as often as a lintel, stone round it, guards at its foot), plainer after.
void gateRule(float era, float h1, float h2, float w, float gf, bool carriage, out vec4 S, out vec4 L) {
    float r1 = fract(sin(h1 * 12.9898 + h2 * 78.233) * 43758.5453), r2 = fract(r1 * 7.31 + 0.13), r3 = fract(r1 * 13.7 + 0.61), r4 = fract(r1 * 29.3 + 0.37);
    bool old = era < 1.5;
    if (carriage) {
        float hw = clamp(w * 0.5 - 0.36, 1.05, old ? 1.38 : 1.28);
        float head = old ? (r1 < 0.36 ? 2.0 : r1 < 0.66 ? 1.0 : 0.0) : (r1 < 0.50 ? 0.0 : r1 < 0.80 ? 2.0 : 1.0);
        float sur = !old ? 0.0 : head > 0.5 ? (r2 < 0.50 ? 1.0 : 0.0) : (r2 < 0.35 ? 0.0 : r2 < 0.55 ? 1.0 : r2 < 0.85 ? 2.0 : 3.0);
        float H = gf - (sur < 0.5 ? 0.34 : sur < 1.5 ? 0.48 : 0.66);
        float pat = old ? (r3 < 0.42 ? 0.0 : r3 < 0.58 ? 1.0 : r3 < 0.72 ? 2.0 : r3 < 0.94 ? 3.0 : 4.0) : (r3 < 0.6 ? 0.0 : 3.0);
        float fill = head > 0.5 ? (r4 < 0.28 ? 0.0 : r4 < 0.56 ? 1.0 : r4 < 0.78 ? 2.0 : 3.0) : (H > 3.0 && r4 < (old ? 0.40 : 0.75) ? (r4 < 0.2 ? 3.0 : 2.0) : 0.0);
        float paint = old ? floor(r2 * 97.0 - floor(r2 * 97.0 / 11.0) * 11.0) : (r2 < 0.3 ? 0.0 : r2 < 0.5 ? 2.0 : r2 < 0.65 ? 7.0 : r2 < 0.8 ? 9.0 : r2 < 0.9 ? 4.0 : 10.0);
        float ex = (old ? (r1 * 5.0 - floor(r1 * 5.0) < 0.45 ? 1.0 : r1 * 5.0 - floor(r1 * 5.0) < 0.65 ? 2.0 : 0.0) : (r4 > 0.9 ? 2.0 : 0.0))
                 + (r3 * 3.0 - floor(r3 * 3.0) < 0.55 ? 4.0 : 0.0) + (pat < 0.5 && r2 * 9.0 - floor(r2 * 9.0) < 0.14 ? 8.0 : 0.0)
                 + (pat < 1.5 && pat > 0.5 && r4 < 0.5 ? 16.0 : 0.0) + (pat < 0.5 && r4 * 3.0 - floor(r4 * 3.0) < 0.35 ? 32.0 : 0.0);
        S = vec4(hw, H, head, sur); L = vec4(paint, pat, fill, ex);
    } else {
        float light = r4 < 0.6 ? 2.0 : 0.0;                      // a light over the door, behind its bars
        S = vec4(0.50 + 0.07 * r1, light > 0.5 ? 3.02 : 2.52, 0.0, old && r2 < 0.3 ? 2.0 : 0.0);
        L = vec4(old ? floor(r2 * 97.0 - floor(r2 * 97.0 / 11.0) * 11.0) : (r2 < 0.4 ? 0.0 : r2 < 0.7 ? 7.0 : 2.0), old && r3 < 0.25 ? 4.0 : r3 < 0.45 ? 3.0 : 0.0, light, r3 * 3.0 - floor(r3 * 3.0) < 0.4 ? 4.0 : 0.0);
    }
}

// The entresol of an old front (main: ent, entK): p is metres from the middle of the bay and above the ground floor's
// head, ent its height; k 1 a small window in a shallow blind arch, 2 a glazed half-round over the bay, 3 a full low
// storey of square windows. part: 0 the wall, 1 stone or a recess, 2 glass, 3 a frame.
vec3 entresolPart(vec2 p, float ent, float k, float ww, float w, bool inBays, vec3 wallC, vec3 glass, float px, out float part, out float tr) {
    part = 0.0; tr = 0.0;
    float fine = 1.0 - smoothstep(0.02, 0.07, px), ax = abs(p.x), z = p.y;
    vec3 white = vec3(0.955, 0.955, 0.945), iron = vec3(0.300, 0.320, 0.400);
    if (z > ent - 0.12) { tr = z > ent - 0.04 ? 0.40 : 0.20; return vec3(0.0); }   // the string course under the first floor
    if (!inBays) return vec3(0.0);
    if (k > 2.5) {                                               // a low storey: a square window to a bay, a low guard, banded stone
        float hw = min(ww, 0.50), lo = 0.30, hi = ent - 0.30;
        if (ax < hw && z > lo && z < hi) {
            part = 2.0;
            vec3 c = glass;
            if (ax < 0.022 || abs(z - lo - (hi - lo) * 0.55) < 0.020) c = mix(c, white, 0.8 * fine);
            if (z < lo + 0.26 && (abs(fract(p.x / 0.11) - 0.5) > 0.36 || z < lo + 0.035 || z > lo + 0.23)) c = mix(c, iron, 0.75 * fine);
            return c;
        }
        if (ax < hw + 0.07 && z > lo - 0.08 && z <= lo) tr = 0.35;
        else if (px < 0.10 && fract(z / 0.42) < 0.07) tr = 0.14 * (1.0 - smoothstep(0.03, 0.10, px));
        return vec3(0.0);
    }
    if (k > 1.5) {                                               // a glazed half-round over the bay, under a stone archivolt
        float R = min(w * 0.5 - 0.24, ent - 0.20), r = length(p);
        if (r < R) {
            part = 2.0;
            float spoke = abs(fract(atan(z, p.x) * 7.0 / 3.14159) - 0.5) * 3.14159 / 7.0 * r;
            if (r > R - 0.07 || r < 0.18 || (spoke < 0.018 && px < 0.08)) { part = 3.0; return mix(iron, white, 0.35); }
            return glass;
        }
        if (r < R + 0.15) { part = 1.0; tr = r > R + 0.12 || r < R + 0.025 ? 0.40 * fine : 0.0; return mix(wallC, vec3(0.985, 0.970, 0.915), 0.6); }
        return vec3(0.0);
    }
    // a small window of small panes, with a low guard, in a shallow round-headed recess over each bay
    float ra = min(ww + 0.22, w * 0.5 - 0.12), rise = 0.26, sp = ent - 0.22 - rise;
    float Rr = (ra * ra + rise * rise) / (2.0 * rise), cz = sp + rise - Rr;
    bool inRecess = ax < ra && z > 0.10 && (z < sp || length(vec2(p.x, z - cz)) < Rr);
    if (inRecess) {
        float hw = min(ww - 0.04, 0.42), lo = 0.42, hi = sp - 0.02;
        if (ax < hw && z > lo && z < hi) {
            part = 2.0;
            vec3 c = glass;
            vec2 g = abs(fract(vec2(p.x + hw, z - lo) / vec2(hw * 0.5, (hi - lo) / 3.0)) - 0.5);
            if (g.x > 0.44 || g.y > 0.45) c = mix(c, white, 0.75 * fine);
            if (z < lo + 0.22 && (abs(fract(p.x / 0.11) - 0.5) > 0.36 || z > lo + 0.19)) c = mix(c, iron, 0.75 * fine);
            return c;
        }
        part = 1.0;
        bool rim = ax > ra - 0.04 || z < 0.14 || (z > sp && length(vec2(p.x, z - cz)) > Rr - 0.04);
        tr = rim ? 0.38 * fine : 0.0;
        return wallC * vec3(0.880, 0.890, 0.940);                // the recess, in its own shade
    }
    return vec3(0.0);
}

// A leaf of a gate that stands open (config/doors.yaml, open: true), folded back flat against a wall of its passage:
// q is metres from its hinge, at the mouth, and above the ground; lw its width, lh its height. The same paint and
// fields as gatePart draws on a shut leaf, or planks.
vec3 gateLeaf(vec2 q, float lw, float lh, vec4 L, float px, out float tr) {
    float fine = 1.0 - smoothstep(0.02, 0.07, px);
    vec3 paint = gatePaint(L.x);
    tr = 0.0;
    if (q.x < 0.035 || q.x > lw - 0.035 || q.y > lh - 0.045 || q.y < 0.035) { tr = 0.50; return paint * 0.82; }   // its edges
    if (L.y > 3.5) {                                             // planks
        if (abs(fract(q.x / 0.17) - 0.5) > 0.45) tr = 0.32 * fine;
        return paint;
    }
    float x0 = 0.12, x1 = lw - 0.10, tall = lh - 0.14;
    bool three = tall > 2.75;
    float t1 = three ? tall - 0.66 : tall;
    float f = max(gateField(q, vec2(x0, 0.12), vec2(x1, 0.62)), gateField(q, vec2(x0, 0.76), vec2(x1, t1)));
    if (three) f = max(f, gateField(q, vec2(x0, tall - 0.52), vec2(x1, tall)));
    if (f > 0.0) { if (f < 0.022) tr = 0.42 * fine; return paint * 1.05; }
    return paint;
}

// A timber-framed house front drawn by hand (config/houses.yaml, pipeline/houses.py). p: metres along the front from
// its middle, and above its ground. S: half its width, the height of the stone or shop storey under the timber, the
// storeys of timber, where the timber stops (0: at the top of the wall). L: the washes (timber + 4 infill), the
// pattern (0 St Andrew's crosses under the windows, 1 long braces in the piers, 2 studs only, 3 crosses and great
// crossed braces), the windows to a storey, and jetty (dm) + 10 gable (dm) + 1000 what is over the timber (0 nothing,
// 1 render, 2 a slate roof with dormers). H: the wall's height here; over it is the gable, where the house has one.
// part: 0 not the house's (the rule's ground floor stays), 1 timber or infill, 2 glass, 3 a frame.
vec3 houseTimber(float k) { return k < 0.5 ? vec3(0.420, 0.320, 0.250) : k < 1.5 ? vec3(0.480, 0.410, 0.350) : k < 2.5 ? vec3(0.340, 0.320, 0.310) : vec3(0.540, 0.390, 0.250); }
vec3 houseInfill(float k) { return k < 0.5 ? vec3(0.935, 0.870, 0.740) : k < 1.5 ? vec3(0.955, 0.920, 0.820) : k < 2.5 ? vec3(0.905, 0.890, 0.840) : vec3(0.965, 0.955, 0.925); }
float segDist(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
vec3 houseFront(vec2 p, vec4 S, vec4 L, float H, float px, out float part, out float tr) {
    float hw = S.x, gnd = S.y, ns = max(S.z, 1.0), eave = S.w > 0.5 ? min(S.w, H) : H;
    float tk = mod(L.x, 4.0), ik = floor(L.x / 4.0), pat = L.y, nwin = max(L.z, 1.0);
    bool panels = pat > 3.5;                                     // long braces across wide plain panels, no studs: drawn as the braced front without them
    if (panels) pat = 1.0;
    float jet = mod(L.w, 10.0) * 0.1, gable = mod(floor(L.w / 10.0), 100.0) * 0.1, over = floor(L.w / 1000.0);
    vec3 timber = houseTimber(tk), infill = houseInfill(ik), frameC = vec3(0.420, 0.270, 0.220);
    float fine = 1.0 - smoothstep(0.03, 0.10, px);              // far off the studs melt into the infill's tone
    vec3 far = mix(infill, timber, 0.22);
    vec3 wash = mix(far, infill, fine);
    vec3 thin = mix(far, timber, fine);
    part = 1.0; tr = 0.0;
    float x = p.x + hw;                                          // from the house's left end
    float bw = 2.0 * hw / nwin, bi = clamp(floor(x / bw), 0.0, nwin - 1.0), bx = x - (bi + 0.5) * bw;
    float wwh = min(0.48, bw * 0.29);
    float edge = min(fract(x / bw), 1.0 - fract(x / bw)) * bw;   // to the nearest post between two bays
    // under the beam: the ground floor is the rule's; a jetty throws its shadow on the head of it
    if (p.y < gnd - 0.12) {
        if (jet > 0.04 && p.y > gnd - 0.12 - 0.45 * jet) return vec3(0.700, 0.705, 0.790);
        part = 0.0; return vec3(0.0);
    }
    if (p.y < gnd + 0.26) {                                      // the heavy beam the timber stands on
        tr = p.y > gnd + 0.20 || p.y < gnd - 0.08 ? 0.45 : 0.0;
        return timber * (jet > 0.04 ? 0.88 : 0.95);
    }
    if (p.y < eave) {
        float sh = (eave - gnd) / ns, k = min(floor((p.y - gnd) / sh), ns - 1.0), y = p.y - gnd - k * sh;
        float ws = 0.80, wh = max(ws + 0.80, sh - 0.30);
        bool winHere = abs(bx) < wwh && y > ws && y < wh;
        if (winHere) {                                           // a window of small panes in a dark frame
            if (abs(bx) > wwh - 0.06 || y < ws + 0.06 || y > wh - 0.06) { part = 3.0; return frameC; }
            vec2 g = abs(fract(vec2(bx + wwh, y - ws) / vec2(0.22, 0.26)) - 0.5);
            if ((abs(bx) < 0.025 || abs(y - ws - (wh - ws) * 0.62) < 0.025) || ((g.x > 0.44 || g.y > 0.44) && px < 0.05)) { part = 3.0; return mix(frameC, vec3(0.86, 0.85, 0.80), 0.25); }
            part = 2.0; return vec3(0.600, 0.660, 0.740);
        }
        if (y < 0.18 || x < 0.16 || x > 2.0 * hw - 0.16) { if (y < 0.03) tr = 0.35; return timber; }   // the storey's sill beam, the corner posts
        if (edge < 0.08) return timber;                          // a post between two bays
        if (abs(y - ws + 0.05) < 0.06 || (abs(y - wh - 0.05) < 0.06 && (pat < 0.5 || pat > 1.5))) return thin;   // the rails at sill and head (braced fronts: at the sill only)
        bool under = abs(bx) < wwh + 0.10 && y < ws - 0.11;
        if (under && (pat < 0.5 || pat > 2.5)) {                 // a St Andrew's cross under the window
            vec2 a = vec2(-wwh - 0.06, 0.18), b = vec2(wwh + 0.06, ws - 0.11);
            if (segDist(vec2(bx, y), a, b) < 0.045 || segDist(vec2(bx, y), vec2(a.x, b.y), vec2(b.x, a.y)) < 0.045) return thin;
            return wash;
        }
        // the piers between the windows: close studs, and in two patterns long braces across them
        float pl = abs(bx) - wwh - 0.10, pw = bw * 0.5 - wwh - 0.20;   // across the pier, from the window side; its width
        bool crossed = pw > 0.35 && !under && pat > 2.5 && pl > -0.02 && pl < pw + 0.02;
        if (pw > 0.35 && !under && (pat > 0.5 && pat < 1.5 || pat > 2.5)) {
            vec2 q = vec2(pl, y);
            if (pat < 1.5 ? segDist(q, vec2(pw, 0.18), vec2(0.0, sh)) < 0.055
                          : (segDist(q, vec2(pw, 0.18), vec2(0.0, sh)) < 0.055 || segDist(q, vec2(0.0, 0.18), vec2(pw, sh)) < 0.055)) return thin;
        }
        if (crossed) return wash;                                // a pier crossed by great braces has no studs
        if (panels) return wash;
        float sp = pat > 0.5 && pat < 1.5 ? 0.40 : pat > 2.5 ? 0.62 : 0.48;   // studs: close and thin on a braced front, wider where saltires cross it
        if (abs(fract(x / sp) - 0.5) * sp < (pat > 0.5 && pat < 1.5 ? 0.032 : 0.040)) return thin;
        return wash;
    }
    if (p.y < H) {                                               // over the timber, where the block is taller than the house
        if (over < 0.5) { part = 0.0; return vec3(0.0); }
        float y = p.y - eave;
        if (over > 1.5 && y < 4.5) {                             // a steep slate roof, and a dormer to each bay
            vec3 slate = vec3(0.560, 0.600, 0.670);
            if (abs(bx) < 0.62 && y > 0.70 && y < 2.40 + 0.50 * (1.0 - abs(bx) / 0.62)) {
                if (y > 2.40) { if (y > 2.34 + 0.50 * (1.0 - abs(bx) / 0.62)) tr = 0.45; return slate * 0.86; }
                if (abs(bx) < 0.40 && y > 0.95 && y < 2.20) { part = 2.0; if (abs(bx) < 0.025 || abs(y - 1.75) < 0.025) part = 3.0; return part > 2.5 ? vec3(0.90, 0.89, 0.85) : vec3(0.600, 0.660, 0.740); }
                part = 3.0; return vec3(0.935, 0.925, 0.890);
            }
            if (y < 0.10) tr = 0.40;
            if (px < 0.05 && fract(y / 0.20) < 0.10) tr = max(tr, 0.15);
            return slate;
        }
        return vec3(0.940, 0.920, 0.870);                        // render
    }
    // the gable: a window, a collar, the posts, the verge boards; curved braces under the peak of the third pattern
    float gy = p.y - H;
    if (gable < 0.05) { part = 0.0; return vec3(0.0); }
    if (segDist(vec2(abs(p.x), gy), vec2(hw, 0.0), vec2(0.0, gable)) < 0.20) return timber;
    if (gy < 0.14) return timber;
    float wt = 0.30 + min(1.30, gable * 0.42);
    if (abs(p.x) < 0.44 && gy > 0.30 && gy < wt) {
        if (abs(p.x) > 0.38 || gy < 0.36 || gy > wt - 0.06 || abs(p.x) < 0.022) { part = 3.0; return frameC; }
        part = 2.0; return vec3(0.600, 0.660, 0.740);
    }
    if (abs(gy - wt - 0.08) < 0.07) return timber;               // the collar
    if (pat > 2.5 && gy > wt + 0.15 && abs(length(vec2(p.x, gy - wt - 0.15)) - hw * 0.45) < 0.06) return thin;
    if (abs(p.x) < 0.07 && gy > wt) return timber;               // the king post
    if (abs(fract(p.x / 0.48) - 0.5) * 0.48 < 0.040) return thin;
    return wash;
}

// A quay's hand-laid paving (config/quays.yaml, pipeline/quays.py marks): its code and the angle of its joints come in
// the ground's two middle bytes. Setts, flags, asphalt, concrete, gravel, each a wash of its own; the joints of setts,
// flags and concrete slabs drawn by rule along the piece's long side, and gone where they would be finer than a pixel.
vec3 paving(float code, float angByte, vec2 p) {
    float a = (angByte - 1.0) / 254.0 * 3.14159265;
    vec2 d = vec2(cos(a), -sin(a));                       // the long side, from Lambert-93 (north up) to the viewer's x, z
    vec2 q = vec2(dot(p, d), dot(p, vec2(-d.y, d.x)));
    vec2 size = code < 1.5 ? vec2(0.20, 0.14) : code < 2.5 ? vec2(0.90, 0.60) : vec2(2.50, 2.50);
    vec2 g = q / size;
    if (code < 2.5) g.x += 0.5 * mod(floor(g.y), 2.0);   // setts and flags: each course shifted by half
    vec2 cell = floor(g);
    float h = fract(sin(dot(cell, vec2(12.9898, 78.233))) * 43758.5453);
    vec2 f = (0.5 - abs(fract(g) - 0.5)) * size;        // metres to the nearest joint, along and across
    float px = max(length(fwidth(q)), 1e-4);
    float jw = code < 1.5 ? 0.012 : 0.008;
    float joint = (1.0 - smoothstep(jw, jw + px, min(f.x, f.y))) * (1.0 - smoothstep(0.012, 0.05, px));
    vec3 c = code < 1.5 ? vec3(0.775, 0.780, 0.795) * (0.95 + 0.10 * h)      // granite setts, grey, each its own
           : code < 2.5 ? vec3(0.905, 0.880, 0.825) * (0.97 + 0.06 * h)      // limestone flags, pale and warm
           : code < 3.5 ? vec3(0.715, 0.730, 0.760)                           // asphalt: a darker, cooler grey
           : code < 4.5 ? vec3(0.870, 0.865, 0.845) * (0.98 + 0.04 * h)      // concrete in slabs
           : vec3(0.930, 0.885, 0.770);                                       // gravel
    if (code < 1.5 || (code > 1.5 && code < 2.5) || (code > 3.5 && code < 4.5)) c *= 1.0 - (code < 1.5 ? 0.24 : 0.16) * joint;
    return c;
}

void main(void) {
    float cls = floor(vColor.r * 255.0 / 40.0 + 0.5);
    float era = cls < 1.5 ? floor(vColor.r * 255.0 - cls * 40.0 + 0.5) : 0.0;   // walls and roofs: the building's period
    float h1 = floor(vColor.g * 255.0 + 0.5);
    float h2 = floor(vColor.b * 255.0 + 0.5);
    vec3 n = normalize(vNormalW);
    float ndl = dot(n, normalize(mix(normalize(LIGHT_DIR), uSun.xyz, uSun.w)));
    bool wall = cls < 0.5;
    bool building = cls < 1.5;
    bool tree = cls > 5.5;
    bool crown = tree && vColor.a > 0.89;
    // the place this belongs to, if it keeps hours, and whether it is shut at this hour
    float place = floor(vShop + 0.5);
    bool timed = place > 0.5 && uHoursRows > 0.5;
    // Scripted pictures retain the green trade byte but keep the older untimed lighting rule.
    vec3 hours = place>0.5 && abs(uHoursRows)>0.5
        ? texelFetch(uHours,ivec2(mod(place,256.0),floor(place/256.0)),0).rgb : vec3(1.0,0.0,0.0);
    gShutterTag = hours.b;
    bool shut = hours.r < 0.5;
    bool prop = tree && vColor.a > 0.08 && !crown;        // street furniture; alpha is its material
    // lettering on a shop fascia: a quad per letter, cut out of a distance field. It thins with distance
    // and is gone by 45 m, where it would only flicker.
    bool letter = prop && vColor.a > 0.81;
    if (letter) {
        float d = texture2D(uGlyphs, vUv0).r;
        if (vDepth > 45.0 || d < 0.74 + 0.20 * smoothstep(20.0, 45.0, vDepth)) discard;
        // no shop's name runs across a door drawn by hand
        for (int di = 0; di < 4; di++) {
            vec4 dAt = uDoorAt[di];
            vec2 rel = vWorld.xz - dAt.xy;
            if (uDoorS[di].x > 0.0 && abs(dot(rel, dAt.zw)) < 1.5 && abs(dot(rel, vec2(-dAt.w, dAt.z))) < uDoorS[di].x + 0.5) discard;
        }
    }
    // graffiti and the hand works on walls (graffiti_rule.py): COLOR_0.b 16 + 100 x its opacity. Thinned, the paint
    // leans towards the pale stone of a wall and lets the paper's blotches through; at 0 it is not drawn.
    bool graffiti = prop && vColor.a > 0.64 && vColor.a < 0.652 && h2 > 15.5;
    float gOp = graffiti ? clamp((h2 - 16.0) / 100.0, 0.0, 1.0) * uGraffiti : 1.0;
    if (graffiti && gOp < 0.02) discard;
    // winter: a crown is its branches and twigs. Near, only they are drawn and the street shows through between them;
    // further off the gaps fill, patch by patch, with the pale haze a bare crown makes at a distance, so that a tree
    // far down a quay is a soft grey mass and never a bare pole with nothing on it.
    float twig = 0.0;
    if (crown && uSeason.y > 0.5) {
        vec3 q = vWorld + vec3(h1, h2, h1 + h2) * 0.37;
        vec4 nz = texture2D(uPaper, q.xz * 0.045 + q.y * 0.03);
        // branches: strokes that climb each lump of the crown from below, round it by its own normal, wavering and
        // leaning as they go; twice as many in its middle and four times in its upper part, each of them forking
        // off one below it, and none over the top of the lump or under its very bottom, where they would meet in a star
        float az = atan(n.z, n.x) * 0.15915;
        float lvl = clamp(floor((n.y + 0.55) * 2.2), 0.0, 2.0);
        float b = (az * (7.0 + mod(h2, 4.0)) + (nz.g - 0.5) * 0.9 + 0.06 * q.y) * exp2(lvl);
        float fb = min(fwidth(b), 0.3);                // (not across the seam where the angle wraps round)
        // a branch some 6 cm thick low down and 3 cm in the top, whatever the girth of the lump (its radius from the
        // crown's, carried in the second texture coordinates)
        float gap = 6.283 * 0.7 * vUv1.x * sqrt(max(1.0 - n.y * n.y, 0.04)) / ((7.0 + mod(h2, 4.0)) * exp2(lvl));
        float wb = max((0.03 - 0.006 * lvl) / max(gap, 0.05), 0.7 * fb);
        float branch = (1.0 - smoothstep(wb, wb + fb, abs(fract(b + 0.5) - 0.5))) * (1.0 - smoothstep(0.55, 0.85, n.y)) * smoothstep(-0.97, -0.82, n.y);
        // twigs: a finer, broken crossing set on the crown's upper and outer part
        vec3 qq = q + (nz.gba - 0.5) * 2.2;
        float t = (qq.x - 0.45 * qq.y + 0.7 * qq.z) * 0.9;
        float wt = max(0.022, 0.6 * fwidth(t));
        float fine = (1.0 - smoothstep(wt, wt + fwidth(t), abs(fract(t) - 0.5))) * step(0.45, nz.r) * smoothstep(-0.4, 0.3, n.y);
        twig = max(branch, 0.8 * fine);
        float haze = smoothstep(30.0, 75.0, vDepth);
        if (twig < 0.5 && texture2D(uPaper, q.xz * 0.13 + q.y * 0.11).b > haze * 1.15) discard;
    }

    // every building and every tree has its own id, so that an ink line falls between neighbours
    // street furniture shares two low ids: its outline against the ground fades with distance like a kerb's
    // ground covers take ids 8 to 13, so a line can fall between lawn, gravel and paving
    float cover = cls > 3.5 && cls < 4.5 && vColor.a < 0.89 ? floor(vColor.a * 255.0 / 40.0 + 0.5) : 0.0;
    // buildings and trees take even ids; an opening in a wall takes its wall's id + 1, which the composite
    // pass treats as fine detail
    // the parts of a shop front drawn by hand take an id for each wash, so that an ink line falls where one meets another
    bool handPart = prop && vColor.a > 0.64 && vColor.a < 0.665;
    float id = letter ? 16.0 + 2.0 * mod(h1 + h2 * 7.0, 119.0) : graffiti ? 254.0 : handPart ? 16.0 + 2.0 * mod(h1 * 5.0 + h2 * 3.0 + (vColor.a > 0.652 ? 61.0 : 17.0), 119.0) : prop ? 6.0 + mod(h1, 2.0) : building || tree ? 16.0 + 2.0 * mod(h1 + h2 * 7.0 + (crown ? 3.0 : 0.0), 119.0)
             : cover > 0.5 ? 7.0 + cover : cls;
    vec3 col;

    // ---- facade: windows, doors and shopfronts laid out by rule on walls that face a street or courtyard.
    // vUv0 = metres along the facade and above the ground, vUv1 = facade length and wall height.
    float opening = 0.0;          // 1 glass, 2 door
    vec3 openCol = vec3(1.0);
    float trim = 0.0;             // shadow lines: string course, cornice, sills, balcony rails
    vec3 band = vec3(0.0);        // shop fascia colour, if any
    float lean = -1.0;            // how far a shopfront colour leans away from the wall, when it says so itself
    bool unlit = false;           // the part of an opening that is no glass: a frame, a door leaf, a shutter
    float over = 0.0;             // how much of the glass here is behind ironwork: a railing stays a dark line against a lit window
    vec3 deco = vec3(0.0);        // what a period puts on the wall: shutters, a stone surround, a spandrel, a parapet
    float decoLean = 0.0;         // and how far the wall leans towards it
    float windowLight = 1.0;     // light falls off below bakery lamps and in deep reveals
    float spotLight = -1.0;    // a gallery spot returns the colours of the work beneath it
    float boxLit = 0.0;           // a sign box lit from inside
    float wseed = fract(sin(h1 * 12.9898 + h2 * 78.233) * 43758.5453);   // which windows are lit at night: per wall, or per window
    if (wall && vColor.a > 0.7) {
        // a wall that holds a real shop says so: its kind in the alpha, its first bay and bay count next to the height
        float code = floor(vColor.a * 255.0 + 0.5);
        float kind = code > 252.0 ? -1.0 : floor((code - 181.0) / 6.0);
        float seg = floor(vUv1.y / 128.0);
        float sFirst = mod(seg, 128.0), sCount = floor(seg / 128.0);
        float U = vUv1.x, H = vUv1.y - seg * 128.0, u = vUv0.x, v = vUv0.y;
        // a door drawn by hand stands somewhere in this wall: the rule then draws none of its own
        bool handDoor = false;
        // and where along the wall it stands (u, 1 if there): no opening of the rule that its frame as drawn would meet
        // (gateTop) is drawn at all, so that none is left cut in two
        vec2 hdBox[4];
        for (int di = 0; di < 4; di++) {
            hdBox[di] = vec2(0.0);
            vec4 dAt = uDoorAt[di];
            if (uDoorS[di].x <= 0.0 || dot(n.xz, dAt.zw) < 0.75) continue;
            vec2 rel = vWorld.xz - dAt.xy;
            if (abs(dot(rel, dAt.zw)) > 1.5) continue;
            float along = dot(rel, vec2(-dAt.w, dAt.z));
            float du = vUv0.x - (dFdx(along) * dFdx(vUv0.x) + dFdy(along) * dFdy(vUv0.x) >= 0.0 ? along : -along);   // where along the wall it stands
            if (du > -0.5 && du < U + 0.5) { handDoor = true; hdBox[di] = vec2(du, 1.0); }
        }
        float bayW = bayWidth(era, h1);
        float margin = 0.55;
        float nb = floor((U - 2.0 * margin) / bayW);
        if (nb >= 1.0 && H > 3.2) {
            float w = (U - 2.0 * margin) / nb;
            float bu = (u - margin) / w;
            float bi = floor(bu);
            float fu = (bu - bi - 0.5) * w;                       // metres from the middle of the bay
            bool inBays = bi >= 0.0 && bi < nb;
            float gf = H < 7.0 ? min(H, 3.0) : 3.7;               // height of the ground floor
            float m3 = mod(h2, 3.0);
            float fh = era < 0.5 ? 2.95 + m3 * 0.12 : era < 1.5 ? 2.72 + m3 * 0.08 : era < 2.5 ? 3.12 + m3 * 0.07 : era < 4.5 ? 3.02 + m3 * 0.08
                     : era < 5.5 ? 2.92 + m3 * 0.06 : era < 7.5 ? 2.72 + m3 * 0.05 : 2.88 + m3 * 0.08;   // height of an upper floor
            float nfl = floor((H - gf + 0.35) / fh);
            // where IGN counts the building's levels the wall is divided into that many floors (export.py: _storeys)
            float storeys = era > 0.5 ? floor(h2 / 16.0) : 0.0;
            float fhs = (H - gf - 0.25) / max(storeys, 1.0);
            bool byCount = storeys > 0.5 && fhs > 2.35 && fhs < 3.90;
            if (byCount) { fh = fhs; nfl = storeys; }
            // half the width of a window: narrow before 1850, a French window after, wide between the wars, post to post after 1940
            float ww = era < 0.5 ? min(1.25, w * 0.48) * 0.5 : era < 1.5 ? min(0.50, w * 0.27) : era < 3.5 ? min(0.60, w * 0.25) : era < 4.5 ? min(0.58, w * 0.24)
                     : era < 5.5 ? min(1.05, w * 0.36) : era < 6.5 ? w * 0.5 - 0.10 : era < 7.5 ? min(0.70, w * 0.26) : 0.60;
            float pxu = fwidth(u), pxv = fwidth(v);                // how much of the wall a pixel covers: fine lines fade with it
            // The entresol: a low storey between the shop and the first floor, on some fronts before 1850 (one in four, by
            // lot, the same on every wall of the building), where the wall is tall enough to keep its upper floors 2.55 m
            // high or more over it. It reads as a small window in a shallow blind arch over each bay (1), a glazed
            // half-round over each shop (2), or a full low storey of square windows (3). The ground floor keeps its
            // height (the shops' fascias and blinds are built to it); the floors over it move up. A row whose entresol
            // was seen says so by hand (config/houses.yaml, entresol: on the wall the entry stands on, a front the rule
            // draws as old), and that overrides the lot.
            float ent = 0.0, entK = 0.0;
            if (era > 0.5 && era < 1.5 && H > 11.5 && nb >= 2.0 && gf > 3.5) {
                float re = fract(sin(h1 * 3.731 + h2 * 17.37) * 9137.531);
                if (re < 0.26) { ent = 1.55 + 0.30 * fract(re * 23.17); entK = re < 0.11 ? 3.0 : re < 0.20 ? 1.0 : 2.0; }
            }
            for (int hn = 0; hn < 4; hn++) {
                vec4 hS = uHouseS[hn], hA = uHouseAt[hn], hL = uHouseL[hn];
                if (hS.x <= 0.0 || hL.y < 9.5 || dot(n.xz, hA.zw) < 0.75) continue;
                vec2 rel = vWorld.xz - hA.xy;
                if (abs(dot(rel, hA.zw)) > 3.0) continue;
                float along = dot(rel, vec2(-hA.w, hA.z));
                float du = vUv0.x - (dFdx(along) * dFdx(vUv0.x) + dFdy(along) * dFdy(vUv0.x) >= 0.0 ? along : -along);   // where along this wall the entry stands
                if (du < -0.5 || du > U + 0.5 || era < 0.5 || era > 3.5 || H < 9.0 || gf < 3.5) continue;
                entK = hL.y - 10.0; ent = entK > 0.5 ? hS.y : 0.0;
            }
            if (ent > 0.0) {                                       // IGN's count of levels takes the entresol for one, or leaves it out:
                float n2 = byCount ? storeys - 1.0 : floor((H - gf - ent + 0.35) / fh);   // the count less one first, then the count
                float f2 = byCount ? (H - gf - ent - 0.25) / max(n2, 1.0) : fh;            // (where it was not believed, the period's height)
                if (byCount && !(f2 >= 2.55 && f2 < 3.90 && n2 >= 2.0)) { n2 = storeys; f2 = (H - gf - ent - 0.25) / n2; }
                if (f2 >= 2.55 && f2 < 3.90 && n2 >= 2.0) { fh = f2; nfl = n2; } else { ent = 0.0; entK = 0.0; }
            }
            float gu = gf + ent;                                   // where the upper floors begin
            // a door drawn by hand: this bay's opening on this floor, with its trim, shutters and rail, is left out whole
            // where it would meet the door's frame (a shop front over all of its bays), and drawn whole where not
            bool skipBay = false;
            if (handDoor && inBays) {
                float uc = margin + (bi + 0.5) * w;
                float fl = v > gu ? floor((v - gu) / fh) : -1.0;
                float ext = v > gf ? (era < 0.5 ? ww + 0.30 : era < 4.5 ? ww + 0.36 : w * 0.5) : (era > 5.5 ? w * 0.5 : ww + 0.10);
                float lo = uc - ext, hi = uc + ext;
                if (v <= gf && kind > -0.5) {
                    lo = uc - w * 0.5; hi = uc + w * 0.5;
                    if (sCount > 0.5 && bi >= sFirst && bi < sFirst + sCount) { lo = margin + sFirst * w; hi = lo + sCount * w; }
                }
                // the lowest the opening reaches on this floor, with its sill, its balcony, its spandrel (as each front below draws it)
                // and, for a front of 1850-1914, how wide it is down there and how wide the moulding high over it is
                float low = 0.0, high = 1000.0, hext = 0.0;
                if (v > gf && v <= gu) {                          // the entresol's window, as entresolPart draws it
                    float e2 = entK > 1.5 && entK < 2.5 ? w * 0.5 - 0.12 : ww + 0.26;
                    low = gf + (entK > 1.5 && entK < 2.5 ? 0.0 : 0.12); lo = uc - e2; hi = uc + e2;
                } else if (v > gu) {
                    if (era < 0.5) {
                        bool balc = nfl >= 4.0 && mod(h1, 3.0) < 2.0 && (fl == 1.0 || fl == nfl - 2.0);
                        low = balc ? 0.02 : 0.40; lo = uc - ww - (balc ? 0.30 : 0.10); hi = 2.0 * uc - lo;
                    }
                    else if (era < 1.5) {
                        float sw = min(0.32, w * 0.5 - ww - 0.05);
                        low = 0.70; lo = uc - ww - (mod(h2, 4.0) > 1.5 && sw > 0.16 ? sw : 0.07); hi = 2.0 * uc - lo;
                    }
                    else if (era < 4.5) {
                        bool nine = era > 3.5;
                        bool along = !nine && nfl >= 4.0 && (fl == nfl - 1.0 || (fl == 1.0 && (era < 2.5 || mod(h1, 3.0) > 0.5)));
                        bool own = nine && nfl >= 3.0 && (fl == 1.0 || fl == nfl - 1.0 || mod(bi + fl * 2.0 + h2, 5.0) < 1.0);
                        float sw = min(0.31, w * 0.5 - ww - 0.15);
                        bool leaves = !nine && sw > 0.14 && mod(h2, 4.0) < (era < 2.5 ? 1.0 : 2.0);
                        low = along || own ? 0.0 : 0.35;
                        float e = along ? w * 0.5 : max(ww + 0.14, max(leaves ? ww + 0.015 + sw : 0.0, own ? ww + 0.25 : 0.0));
                        lo = uc - e; hi = uc + e;
                        // the main floors' moulding and its brackets, high over the window
                        if (!nine && (fl == 1.0 || (era < 2.5 && fl == 0.0))) { high = gu + fl * fh + min(fh - 0.42, 2.62) - 0.21; hext = ww + 0.29; }
                    }
                    else if (era < 5.5) low = mod(bi + floor(h2 / 16.0), 4.0) < 1.0 ? 0.0 : 0.95;
                    else if (era < 6.5) low = mod(h1, 8.0) < 4.0 ? 0.0 : 0.07;
                    else if (era < 7.5) low = mod(bi + floor(h2 / 4.0), 3.0) < 1.0 ? 0.10 : 0.90;
                    else low = 0.08;
                    low += gu + fl * fh;
                }
                for (int di = 0; di < 4; di++) {
                    vec2 b = hdBox[di];
                    if (b.y < 0.5) continue;
                    float t = gateTop(max(0.0, max(lo - b.x, b.x - hi)), uDoorS[di], uDoorL[di].w, 0.08);
                    if (t > 0.0 && low < t) skipBay = true;
                    t = gateTop(max(0.0, abs(uc - b.x) - hext), uDoorS[di], uDoorL[di].w, 0.08);
                    if (hext > 0.0 && t > 0.0 && high < t) skipBay = true;
                }
            }
            inBays = inBays && !skipBay;
            bool brick = brickFront(era, h1);
            float rnd = fract(sin(dot(vec2(bi + h1, floor((v - gu) / fh) * 7.0 + h2), vec2(12.9898, 78.233))) * 43758.5453);
            vec3 glass = mix(vec3(0.640, 0.710, 0.800), vec3(0.720, 0.770, 0.830), rnd);   // one quiet blue-grey, barely varied
            wseed = fract(rnd * 7.31 + 0.13);
            if (v > gu && era > 0.5) {
                // ---- a front of its period
                float fl = floor((v - gu) / fh), fv = v - gu - fl * fh;
                bool floorHere = inBays && fl < nfl;
                vec3 pale = vec3(0.985, 0.970, 0.915), iron = vec3(0.300, 0.320, 0.400), white = vec3(0.955, 0.955, 0.945);
                float hk = mod(floor(h2 / 4.0), 4.0);
                if (brick && pxv < 0.05) trim = 0.09 * step(fract(v / 0.15), 0.14) * (1.0 - smoothstep(0.02, 0.05, pxv));   // courses of brick, close to
                if (era < 1.5) {
                    // before 1850, the faubourg house: plaster, a tall narrow window, shutters folded back against the wall
                    float sill = 0.78, top = min(fh - 0.30, 2.42);
                    float sw = min(0.32, w * 0.5 - ww - 0.05);
                    bool shutters = mod(h2, 4.0) > 1.5 && sw > 0.16;                                                  // one front in two keeps them
                    if (floorHere && fv > sill && fv < top) {
                        if (abs(fu) < ww) {
                            opening = 1.0; openCol = glass;
                            float bar = (abs(fu) < 0.022 || abs(fv - (sill + (top - sill) * 0.64)) < 0.020) ? 1.0 - smoothstep(0.02, 0.06, pxu) : 0.0;   // the casement's cross
                            openCol = mix(openCol, white, 0.8 * bar);
                            if (abs(fv - sill - 0.34) < 0.022) { over = 0.75 * (1.0 - smoothstep(0.03, 0.09, pxv)); openCol = mix(openCol, iron, over); }   // a bar across it
                        } else if (shutters && abs(fu) < ww + sw) {
                            float lou = step(fract(fv / 0.075), 0.34) * (1.0 - smoothstep(0.015, 0.06, pxv));
                            deco = (hk < 0.5 ? vec3(0.760, 0.775, 0.770) : hk < 1.5 ? vec3(0.640, 0.725, 0.790) : hk < 2.5 ? vec3(0.670, 0.760, 0.680) : vec3(0.790, 0.755, 0.690)) * (1.0 - 0.30 * lou);
                            decoLean = 0.92;
                            if (abs(fu) > ww + sw - 0.03 || fv < sill + 0.03 || fv > top - 0.03) trim = 0.22 * (1.0 - smoothstep(0.03, 0.09, pxu));   // the leaf's edge
                        }
                    } else if (floorHere && abs(fu) < ww + 0.07 && fv > sill - 0.08 && fv <= sill) trim = 0.35;      // sill
                    if (fl > 0.5 && fl < nfl && fv < 0.05) trim = 0.20;                                               // a plain band at each floor
                    if (H - v < 0.30 && H - v > 0.17) trim = 0.35;                                                    // a slim cornice
                } else if (era < 4.5) {
                    // 1851-1914: the Haussmann rule and what came of it. Cut stone, a French window in a stone surround, a balcony
                    // along the second floor and the top one; after 1870 plainer; about 1900 in stone still or in brick with stone
                    // bands, a shallow arch over the window and a balconet of its own to a window.
                    // What the street photographs added (pipeline/reference.py): the balcony stands on brackets and throws a
                    // shadow, the top one on a cornice of small blocks; the main floors have a moulding over each window; and
                    // many fronts keep folding shutters, white or pale grey.
                    bool nine = era > 3.5;
                    bool along = !nine && nfl >= 4.0 && (fl == nfl - 1.0 || (fl == 1.0 && (era < 2.5 || mod(h1, 3.0) > 0.5)));
                    bool own = nine && nfl >= 3.0 && (fl == 1.0 || fl == nfl - 1.0 || mod(bi + fl * 2.0 + h2, 5.0) < 1.0);
                    float sill = along || own ? 0.10 : 0.42, top = min(fh - 0.42, 2.62);
                    float head = nine ? top - 0.11 * (fu * fu) / (ww * ww) : top;
                    float sw = min(0.31, w * 0.5 - ww - 0.15);                                                        // a folded leaf
                    vec3 stone = eraWall(era, h1), inShade = stone * vec3(0.700, 0.725, 0.810);
                    bool leaves = !nine && sw > 0.14 && mod(h2, 4.0) < (era < 2.5 ? 1.0 : 2.0);                       // one front in four, then one in two
                    if (floorHere && abs(fu) < ww && fv > sill && fv < head) {
                        opening = 1.0; openCol = glass;
                        float bar = (abs(fu) < 0.024 || abs(fv - (top - 0.52)) < 0.020) ? 1.0 - smoothstep(0.02, 0.06, pxu) : 0.0;                // two leaves under a fanlight
                        openCol = mix(openCol, white, 0.8 * bar);
                    } else if (leaves && floorHere && abs(fu) > ww + 0.015 && abs(fu) < ww + 0.015 + sw && fv > sill + 0.03 && fv < top) {
                        float lou = step(fract(fv / 0.07), 0.34) * (1.0 - smoothstep(0.015, 0.06, pxv));
                        deco = (mod(h2, 8.0) < 4.0 ? vec3(0.885, 0.895, 0.895) : vec3(0.770, 0.812, 0.845)) * (1.0 - 0.28 * lou); decoLean = 0.94;
                        float leaf = abs(fu) - ww - 0.015;                                                           // across the leaf: its edges, and the fold down its middle
                        if (leaf > sw - 0.022 || leaf < 0.018 || abs(leaf - sw * 0.5) < 0.010 || fv > top - 0.035 || fv < sill + 0.065)
                            trim = 0.62 * (1.0 - smoothstep(0.04, 0.14, pxu));
                    } else if (floorHere && abs(fu) < ww + 0.13 && fv > sill - 0.07 && fv < top + 0.17) {
                        deco = pale; decoLean = brick ? 0.80 : 0.62;                                                   // the stone surround
                        if (fv > top + 0.10) trim = 0.42;                                                             // the moulding over it
                        else if (abs(fu) > ww + 0.105) trim = 0.34 * (1.0 - smoothstep(0.04, 0.12, pxu));             // and its outer edge
                    }
                    // the main floors: a moulding over the window, on its own small shelf
                    bool main = !nine && floorHere && (fl == 1.0 || (era < 2.5 && fl == 0.0));
                    if (main && abs(fu) < ww + 0.28 && fv > top + 0.13 && fv < top + 0.34) {
                        float m = fv - (top + 0.13);
                        if (m < 0.06) { deco = inShade; decoLean = 0.80 * (1.0 - smoothstep(0.05, 0.16, pxv)); trim = 0.0; }   // the shadow the shelf throws
                        else { deco = pale; decoLean = 0.85; trim = m > 0.165 ? 0.60 * (1.0 - smoothstep(0.05, 0.16, pxv)) : 0.0; }   // the shelf, and the line of its top
                    }
                    // two small brackets under the ends of that shelf (not where a folded shutter lies)
                    if (main && !leaves && abs(abs(fu) - (ww + 0.20)) < 0.055 && fv > top - 0.20 && fv <= top + 0.13) {
                        float taper = (fv - (top - 0.20)) / 0.33;
                        if (abs(abs(fu) - (ww + 0.20)) < 0.022 + 0.033 * taper) {
                            deco = pale; decoLean = 0.85 * (1.0 - smoothstep(0.05, 0.16, pxu));
                            trim = abs(abs(fu) - (ww + 0.20)) > 0.006 + 0.033 * taper ? 0.55 * (1.0 - smoothstep(0.03, 0.10, pxu)) : 0.0;
                        }
                    }
                    // what carries the balcony of the floor above: brackets on the piers under the second floor, a cornice of
                    // small blocks under the top one, and the shadow of the slab
                    bool upTop = fl + 1.0 == nfl - 1.0, upMain = fl == 0.0 && (era < 2.5 || mod(h1, 3.0) > 0.5);
                    if (!nine && nfl >= 4.0 && (upTop || upMain) && fv > fh - 0.46 && bi >= 0.0 && bi <= nb) {
                        float t = (fv - (fh - 0.46)) / 0.46;                                                          // 0 at the foot of a bracket, 1 under the slab
                        float far = 1.0 - smoothstep(0.07, 0.26, pxu);                                                // from far off only the shadow is left
                        // a bracket on each pier, widening upwards; under the top balcony a row of small blocks instead
                        float off = upTop ? abs(fract(u / 0.54) - 0.5) * 0.54 : w * 0.5 - abs(fu);                    // metres from the middle of a block
                        float wide = upTop ? 0.105 : 0.070 + 0.120 * t;
                        bool block = off < wide && (!upTop || t > 0.52);
                        if (t > 0.46) { deco = inShade; decoLean = 0.90 * (0.62 + 0.38 * far); trim = 0.0; }         // the slab's shadow on the wall
                        if (block && far > 0.02) {
                            deco = mix(deco.r > 0.0 ? deco : stone, pale, far); decoLean = max(decoLean, 0.90 * far);  // the bracket stands out of it, lit
                            trim = off > wide - 0.024 || (!upTop && t < 0.07) || (upTop && t < 0.58) ? 0.70 * far : 0.0;   // its outline
                        }
                        if (upTop && t > 0.36 && t <= 0.46) { deco = pale; decoLean = 0.80; trim = t < 0.39 ? 0.50 : 0.0; }   // the cornice's lower moulding
                    }
                    if (brick && fl < nfl && fv < 0.17 && fl > 0.5 && opening < 0.5) { deco = pale; decoLean = 0.80; trim = fv < 0.03 ? 0.25 : 0.0; }   // a stone band at each floor
                    // ironwork: bars and a rail, along the whole front or across one window
                    bool rails = fl < nfl && ((along && !skipBay && fv < 0.98) || (floorHere && abs(fu) < ww + (own ? 0.24 : 0.0) && fv > (own ? 0.0 : sill) && fv < (own ? 0.98 : sill + 0.52)));
                    if (rails) {
                        float lo = along || own ? 0.11 : sill;
                        if ((along || own) && fv < 0.11) { deco = pale; decoLean = 0.85; trim = fv < 0.028 ? 0.75 : 0.0; }   // the slab: a pale stone edge over a dark line
                        else {
                            float bars = mix(step(fract(u / 0.125), 0.20), 0.20, smoothstep(0.03, 0.10, pxu));
                            float k = max(bars, step(fv - lo, 0.035) + step((along || own ? 0.98 : sill + 0.52) - 0.045, fv));
                            k = min(k, 1.0) * (1.0 - 0.5 * smoothstep(50.0, 160.0, vDepth));
                            if (opening > 0.5) { openCol = mix(openCol, iron, 0.78 * k); over = 0.78 * k; } else { deco = mix(deco.r > 0.0 ? deco : eraWall(era, h1), iron, 0.78 * k); decoLean = max(decoLean, 0.9 * k); }
                        }
                    }
                    if (era < 2.5 && fl < 1.0 && opening < 0.5 && deco.r <= 0.0) trim = max(trim, 0.16 * step(fract(fv / 0.42), 0.07) * (1.0 - smoothstep(0.03, 0.10, pxv)));   // refends on the first floor
                    if (H - v < 0.50 && H - v > 0.20) trim = era < 2.5 ? 0.45 : 0.38;                                  // the cornice
                    if (H - v <= 0.20) { deco = vec3(0.0); trim = max(trim, 0.12); }
                } else if (era < 5.5) {
                    // between the wars: brick or render, a wide window in three lights, a rendered band at sill and lintel
                    float sill = 0.95, top = min(fh - 0.40, 2.35);
                    bool bal = mod(bi + floor(h2 / 16.0), 4.0) < 1.0 && fl < nfl - 0.5;            // a balcony with a solid front, on one bay in four
                    if (floorHere && bal && abs(fu) < w * 0.5 - 0.12 && fv < 1.02) {
                        if (fv < 0.08) trim = 0.5; else { deco = vec3(0.935, 0.915, 0.865); decoLean = 0.85; if (fv > 0.96) trim = 0.3; }
                    } else if (floorHere && abs(fu) < ww && fv > (bal ? 0.10 : sill) && fv < top) {
                        opening = 1.0; openCol = glass;
                        float bar = abs(abs(fu) - ww / 3.0) < 0.022 ? 1.0 - smoothstep(0.02, 0.06, pxu) : 0.0;
                        openCol = mix(openCol, white, 0.8 * bar);
                    } else if (fl < nfl && ((fv > sill - 0.17 && fv <= sill) || (fv >= top && fv < top + 0.17))) {
                        if (brick) { deco = vec3(0.935, 0.915, 0.865); decoLean = 0.80; } else trim = (fv > sill - 0.03 && fv <= sill) || (fv >= top + 0.14) ? 0.28 : 0.0;
                    }
                    if (H - v < 0.22) trim = 0.30;                                                                    // a flat coping
                } else if (era < 6.5) {
                    // 1940-1974: a concrete grid. Glass from post to post over a coloured spandrel, or a balcony along every floor.
                    bool loggia = mod(h1, 8.0) < 4.0;
                    float sill = loggia ? 0.10 : 0.92, top = min(fh - 0.28, 2.45);
                    vec3 panel = hk < 0.5 ? vec3(0.640, 0.720, 0.800) : hk < 1.5 ? vec3(0.890, 0.770, 0.540) : hk < 2.5 ? vec3(0.680, 0.800, 0.740) : vec3(0.850, 0.855, 0.850);
                    if (floorHere && abs(fu) < ww && fv > sill && fv < top) {
                        opening = 1.0; openCol = glass;
                        float bar = (abs(fu) < 0.022 || abs(abs(fu) - ww * 0.5) < 0.018) ? 1.0 - smoothstep(0.02, 0.06, pxu) : 0.0;
                        openCol = mix(openCol, white, 0.75 * bar);
                    } else if (floorHere && !loggia && abs(fu) < ww && fv > 0.07 && fv <= sill) { deco = panel; decoLean = 0.70; }
                    if (loggia && fl < nfl && !skipBay) {
                        if (fv < 0.09) trim = 0.5;                                                                    // the slab runs the whole front
                        else if (fv < 1.02) {
                            bool solid = mod(h2, 2.0) < 1.0;
                            float k = solid ? 1.0 : min(1.0, mix(step(fract(u / 0.11), 0.18), 0.18, smoothstep(0.03, 0.10, pxu)) + step(0.97, fv)) * (1.0 - 0.5 * smoothstep(50.0, 160.0, vDepth));
                            vec3 c = solid ? mix(panel, white, 0.45) : iron;
                            if (opening > 0.5) { openCol = mix(openCol, c, (solid ? 1.0 : 0.78) * k); if (solid) unlit = true; else over = 0.78 * k; }
                            else { deco = mix(eraWall(era, h1), c, k); decoLean = 0.9; }
                            if (solid && fv > 0.97) trim = 0.3;
                        }
                    }
                    if (H - v < 0.20) trim = 0.30;
                } else if (era < 7.5) {
                    // 1975-1999: pale cladding with its joints, a square window in a thick frame, a loggia on one bay in three
                    float sill = 0.90, top = min(fh - 0.32, sill + 1.40);
                    bool recess = mod(bi + floor(h2 / 4.0), 3.0) < 1.0;
                    if (floorHere && recess && abs(fu) < w * 0.5 - 0.20 && fv > 0.10 && fv < top) {
                        opening = 1.0; openCol = glass * 0.90;                                                       // set back, so darker
                        if (fv < 1.00) {
                            float k = min(1.0, step(abs(fract(fv / 0.22) - 0.5), 0.06) * (1.0 - smoothstep(0.03, 0.09, pxv)) + step(0.95, fv));
                            openCol = mix(openCol, mod(h2, 2.0) < 1.0 ? white : iron, 0.8 * k); over = 0.8 * k;
                        }
                    } else if (floorHere && !recess && abs(fu) < ww && fv > sill && fv < top) {
                        opening = 1.0; openCol = glass;
                        if (abs(fu) > ww - 0.07 || fv < sill + 0.07 || fv > top - 0.07 || abs(fu) < 0.02) { openCol = hk < 2.0 ? white : vec3(0.560, 0.500, 0.460); unlit = true; }
                    } else if (pxu < 0.08) {
                        float joint = max(step(abs(fract(u / 0.60) - 0.5), 0.012), step(abs(fract(v / 0.60) - 0.5), 0.012)) * (1.0 - smoothstep(0.02, 0.07, pxu));
                        trim = max(trim, 0.13 * joint);
                    }
                    if (fl < nfl && fv < 0.05 && fl > 0.5 && opening < 0.5) trim = 0.16;
                    if (H - v < 0.20) trim = 0.30;
                } else {
                    // since 2000: tall glazing of uneven width set off the middle of the bay, floor by floor; battens or panels between
                    float r1 = fract(rnd * 3.17 + 0.31), r2 = fract(rnd * 5.93 + 0.57);
                    float hw = mix(0.42, w * 0.5 - 0.30, r1), off = (r2 - 0.5) * max(0.0, w - 2.0 * hw - 0.50);
                    float sill = 0.08, top = fh - 0.30;
                    float k4 = mod(floor(h1 / 4.0), 4.0);
                    if (floorHere && abs(fu - off) < hw && fv > sill && fv < top) {
                        opening = 1.0; openCol = glass;
                        if (fv < 1.02) openCol = mix(openCol, vec3(0.850, 0.890, 0.900), fv > 0.98 ? 0.9 : 0.45);     // a glass guard
                        if (abs(abs(fu - off) - hw) < 0.03) { openCol = vec3(0.360, 0.380, 0.440); unlit = true; }
                    } else if (floorHere && r1 > 0.72 && fv > sill && fv < top && abs(fu - off) < hw + 0.55 && sign(fu - off) == sign(r2 - 0.5)) {
                        deco = hk < 0.5 ? vec3(0.850, 0.560, 0.420) : hk < 1.5 ? vec3(0.660, 0.730, 0.520) : hk < 2.5 ? vec3(0.920, 0.770, 0.420) : vec3(0.480, 0.580, 0.700);   // a coloured panel by the window
                        decoLean = 0.62;
                    } else if (pxu < 0.07) {
                        float step_ = k4 > 0.5 && k4 < 2.5 ? 0.14 : 0.62;                                               // timber or zinc in narrow strips, panels otherwise
                        trim = max(trim, 0.11 * step(abs(fract(u / step_) - 0.5), k4 > 0.5 && k4 < 2.5 ? 0.06 : 0.012) * (1.0 - smoothstep(0.02, 0.07, pxu)));
                    }
                    if (fl < nfl && fv < 0.04 && fl > 0.5 && opening < 0.5) trim = 0.14;
                    if (H - v < 0.16) trim = 0.28;
                }
            } else if (v > gf && ent > 0.0) {
                // ---- the entresol
                float pt, tt;
                vec3 c = entresolPart(vec2(fu, v - gf), ent, entK, ww, w, inBays, eraWall(era, h1), glass, pxu, pt, tt);
                trim = tt;
                if (pt > 2.5) { opening = 2.0; openCol = c; unlit = true; }
                else if (pt > 1.5) { opening = 1.0; openCol = c; }
                else if (pt > 0.5) { deco = c; decoLean = 0.80; }
            } else if (v > gf) {
                float fl = floor((v - gf) / fh), fv = v - gf - fl * fh;
                bool grand = nfl >= 4.0 && mod(h1, 3.0) < 2.0;    // balconies on the second and the top-but-one floor
                bool balcony = grand && (fl == 1.0 || fl == nfl - 2.0);
                float sill = balcony ? 0.12 : 0.50, top = min(fh - 0.50, 2.40);
                if (inBays && fl < nfl) {
                    if (abs(fu) < ww && fv > sill && fv < top) {
                        opening = 1.0;
                        openCol = glass;
                    } else if (abs(fu) < ww + 0.09 && fv > sill - 0.10 && fv <= sill) trim = 0.35;     // sill
                    if (balcony && abs(fu) < ww + 0.28 && fv > 0.90 && fv < 0.96) { trim = 0.5; over = 0.7; }   // a single rail
                }
                if (balcony && !skipBay && fv < 0.07) trim = 0.5;             // the balcony slab runs the whole front
                if (H - v < 0.42 && H - v > 0.24) trim = 0.4;     // cornice under the eave
            } else {
                float dbi = mod(h2, nb);
                bool recent = era > 4.5;                          // since 1915: a glazed hall door, no carriage door
                bool carriage = !recent && w > (era < 0.5 ? 2.85 : 2.55);
                if (v > gf - 0.14) trim = recent ? 0.25 : 0.4;    // string course over the ground floor
                if (era > 1.5 && era < 3.5 && v <= gf - 0.14 && pxv < 0.10) trim = 0.16 * step(fract(v / 0.42), 0.07) * (1.0 - smoothstep(0.03, 0.10, pxv));   // refends: the stone laid in bands
                if (brick && v <= gf - 0.14 && pxv < 0.05) trim = 0.09 * step(fract(v / 0.15), 0.14) * (1.0 - smoothstep(0.02, 0.05, pxv));
                if (code > 252.5 && code < 253.5) {
                    // a front drawn by hand stands on this stretch (export.py HAND_CODE, config/shopfronts.yaml): it draws
                    // the ground floor itself, and between two of its cases the wall is left bare
                } else if (inBays && bi == dbi && !recent && !handDoor) {
                    // before 1915: a coach door or a stair door, drawn (gateRule)
                    vec4 gS, gL;
                    gateRule(era, h1, h2, w, gf, carriage, gS, gL);
                    if (gateDraw(vec2(fu, v), gS, gL, pxu, opening, openCol, trim, deco, decoLean, lean, unlit, over)) {}
                } else if (inBays && bi == dbi && !handDoor) {
                    float dw = recent ? 0.85 : carriage ? 1.10 : 0.62, dh = recent ? 2.40 : carriage ? gf - 0.55 : 2.55;
                    if (abs(fu) < dw && v < dh) {
                        opening = 2.0;
                        float k = mod(h2, 4.0);
                        openCol = k < 0.5 ? vec3(0.380, 0.520, 0.460) : k < 1.5 ? vec3(0.380, 0.480, 0.640)
                                : k < 2.5 ? vec3(0.600, 0.450, 0.340) : vec3(0.640, 0.370, 0.310);
                        if (recent) openCol = abs(fu) > dw - 0.06 || abs(fu) < 0.03 || v > dh - 0.06 ? vec3(0.400, 0.420, 0.480) : vec3(0.640, 0.710, 0.790);   // glass in a steel frame
                        trim = 0.0;
                    }
                } else if (inBays && (kind > 10.5 || (uFront.y == 2.0 && kind == 3.0))) {
                    if (v <= gf - 0.14) {
                        float sh = mod(h1 * 3.0 + sFirst * 7.0 + h2, 60.0);
                        int d = uFront.y==2.0 && uFront.x>=0.0 && uFront.x<16.0 ? int(uFront.x)
                              : int(GA_PICK[int(min(era,8.0))*12 + int(mod(sh,12.0))]);
                        bool pane;
                        vec3 c = gallery(d,sh,u-margin-sFirst*w,sCount*w,v,pxu,kind>10.5 ? code-250.0 : code-202.0,shut,pane,spotLight);
                        trim = 0.0; lean = 0.97; wseed = shut ? 1.0 : 0.0;
                        if (pane) { opening = 1.0; openCol = c; unlit = true; }
                        else { band = c; spotLight = -1.0; }
                    }
                } else if (inBays && (kind > 9.5 || (uFront.y == 1.0 && abs(kind - 2.0) < 0.5))) {
                    // A bakery, drawn from the table of bakery fronts: the design by the shop's hash and the building's period
                    if (v <= gf - 0.14) trim = 0.0;
                    float sh = mod(h1 * 3.0 + sFirst * 7.0 + h2, 60.0);
                    int D = int(uFront.y!=2.0 && uFront.x>=0.0 && uFront.x<20.0 ? uFront.x : BK_PICK[int(min(era, 8.0)) * 12 + int(mod(sh, 12.0))]);
                    if (timed) wseed = shut ? 1.0 : 0.0;
                    float part, tr;
                    vec4 p = front(BK_A[D], BK_B[D], BK_C[D], sh, u - margin - sFirst * w, sCount * w, v, pxu,
                                   shut, kind > 9.5 ? code - 244.0 : 0.0, part, tr);
                    trim = max(trim, tr);
                    windowLight = 0.38 + 0.55*smoothstep(0.12,0.70,p.g);
                    if (p.a > 0.0 && (part < 0.5 || part > 2.5)) { band = p.rgb; lean = p.a; boxLit = part > 2.5 ? 1.0 : 0.0; }
                    else if (p.a > 0.0) { opening = 1.0; openCol = p.rgb; lean = p.a; unlit = part > 1.5; }
                } else if (inBays && (kind==2.0 || kind==3.0 || kind==5.0) && (hours.g>0.0 || uFront.y==3.0)) {
                    if (v <= gf - 0.14) {
                        float sh = mod(h1*3.0+sFirst*7.0+h2,60.0);
                        int trade = hours.g>0.0 ? int(hours.g*255.0+0.5) : 1+int(mod(sh+era*7.0,24.0));
                        bool pane;
                        vec3 c = tradeFront(trade,era,sh,u-margin-sFirst*w,sCount*w,v,code-184.0-kind*6.0,
                                            shut,pxu,pane,spotLight);
                        trim = 0.0; lean = 0.98; wseed = shut ? 1.0 : 0.0;
                        if (pane) { opening = 1.0; openCol = c; unlit = true; }
                        else band = c;
                    }
                } else if (kind > -0.5) {
                    if (v <= gf - 0.14) trim = 0.0;                        // a shopfront covers the wall's own lines
                    // A real shop (OpenStreetMap), drawn by type. The frame is always the Paris devanture en
                    // applique: fascia, pilasters, stall riser, big vitrine, one entrance bay. Japanese
                    // restaurants, and one in four other restaurants and shops, are built with the means of a
                    // machiya front: bare or charred timber, indigo, paper, a lattice, a door curtain.
                    float sh = mod(h1 * 3.0 + sFirst * 7.0 + h2, 60.0);   // one hash per shop
                    bool jp = abs(kind - 1.0) < 0.5 || ((kind < 0.5 || abs(kind - 3.0) < 0.5) && mod(sh, 4.0) < 1.0);
                    float pick = floor(sh / 4.0);
                    // 0 lattice, 1 paper transom and round window, 2 restaurant half-curtain, 3 plain vitrine, 4 shutter,
                    // 5 cafe (awning, folding glazed front), 6 bar (dark, high riser, amber transom), 7 fast food
                    float st = jp ? mod(pick, 3.0) : kind < 0.5 ? 2.0 : kind > 8.5 ? 7.0 : kind > 7.5 ? 6.0 : kind > 6.5 ? 5.0 : kind > 5.5 ? 4.0 : 3.0;
                    float rz = st > 6.5 ? 0.12 : st > 5.5 ? 0.95 : st > 4.5 ? 0.35 : 0.50;   // top of the stall riser
                    // By the clock: an open place is lit at night, a shut one is dark. Two shops in three, and one
                    // café or restaurant in three, pull a shutter down; the others leave a dark window.
                    if (timed) wseed = shut ? 1.0 : 0.0;
                    bool down = shut && (st < 3.5 || st > 4.5) && mod(floor(sh / 2.0) + kind, 3.0) < (kind < 1.5 || kind > 6.5 ? 1.0 : 2.0);
                    vec3 indigo = vec3(0.250, 0.340, 0.540), washi = vec3(0.955, 0.940, 0.895);
                    float k = mod(pick, 6.0);
                    vec3 timber = k < 0.5 ? vec3(0.660, 0.330, 0.290) : k < 1.5 ? vec3(0.330, 0.480, 0.420) : k < 2.5 ? vec3(0.300, 0.400, 0.560)
                                : k < 3.5 ? vec3(0.820, 0.700, 0.420) : k < 4.5 ? vec3(0.500, 0.520, 0.580) : vec3(0.560, 0.300, 0.400);
                    if (jp) timber = st < 0.5 ? vec3(0.330, 0.310, 0.320) : st < 1.5 ? vec3(0.800, 0.670, 0.480) : indigo;
                    else if (abs(kind - 2.0) < 0.5) timber = k < 2.5 ? vec3(0.840, 0.740, 0.500) : k < 4.5 ? vec3(0.600, 0.300, 0.300) : vec3(0.400, 0.500, 0.400);
                    else if (abs(kind - 4.0) < 0.5) timber = vec3(0.860, 0.900, 0.860);                 // pharmacy: pale
                    else if (abs(kind - 5.0) < 0.5) timber = mix(vec3(0.380, 0.420, 0.500), vec3(0.480, 0.440, 0.400), mod(pick, 2.0));
                    else if (st > 6.5) timber = vec3(0.930, 0.920, 0.890);                              // fast food: white, with one loud stripe
                    else if (st > 5.5) timber = k < 1.5 ? vec3(0.220, 0.300, 0.260) : k < 3.5 ? vec3(0.340, 0.200, 0.200) : vec3(0.200, 0.220, 0.300);   // bar: dark
                    else if (st > 3.5 && st < 4.5) timber = vec3(0.700, 0.690, 0.670);                  // closed shop: grey
                    vec3 loud = k < 1.5 ? vec3(0.860, 0.360, 0.240) : k < 3.5 ? vec3(0.930, 0.760, 0.300) : vec3(0.360, 0.620, 0.400);
                    vec3 cloth = st < 0.5 ? indigo : washi;               // the door curtain
                    vec3 mark = st < 0.5 ? washi : st < 1.5 ? vec3(0.800, 0.400, 0.260) : indigo;
                    float ebi = sFirst == dbi ? sFirst + 1.0 : sFirst;
                    bool entry = bi == ebi && (st < 3.5 || st > 4.5);
                    bool moon = jp && st > 0.5 && st < 1.5 && sCount >= 3.0 && bi == ebi + 1.0;   // a boarded bay with a round window
                    float gt = gf - 0.86;                                 // top of the glazing
                    bool food = abs(kind - 2.0) < 0.5, service = abs(kind - 5.0) < 0.5, plainShop = abs(kind - 3.0) < 0.5;
                    float px = fwidth(u);
                    float du = abs(fu);
                    if (inBays && v > gf - 0.80 && v <= gf - 0.14) {      // fascia
                        band = timber; lean = 0.60;
                        // a one-bay front keeps its mark at the left end, which leaves the fascia to the name
                        vec2 c = vec2(sCount < 1.5 ? fu + w * 0.365 : fu, v - (gf - 0.47));
                        if (jp && entry && length(c) < (sCount < 1.5 ? 0.16 : 0.19)) { band = st > 1.5 ? washi : mark; lean = 0.80; }      // one plain disc
                        if (st > 6.5) { band = loud; lean = 0.72; }                                              // fast food: the whole fascia is loud
                        if (abs(kind - 4.0) < 0.5 && entry && max(abs(c.x), abs(c.y)) < 0.20 && min(abs(c.x), abs(c.y)) < 0.07) {
                            band = vec3(0.300, 0.620, 0.420); lean = 0.85;                                         // the green cross
                        }
                    } else if (inBays && v > gt && v <= gf - 0.80) trim = 0.5;   // the shadow of a shallow eave
                    else if (!shut && ((st > 4.5 && st < 5.5) || (food && st > 2.5 && st < 3.5)) && inBays && v <= gt && v > gt - 0.36 - 0.07 * abs(sin(fu * 3.14159 / 0.30))) {
                        // the awning of a cafe or a food shop: a striped valance with a scalloped edge
                        float stripe = mix(step(fract(fu / 0.30), 0.5), 0.5, smoothstep(0.1, 0.3, px / 0.30));
                        band = mix(timber, washi, stripe); lean = 0.75;
                    }
                    else if (inBays && moon && du < w * 0.5 - 0.16 && v <= gt) {
                        float r = length(vec2(fu, v - 1.80));
                        if (r < 0.60) {
                            opening = 1.0; lean = 0.70;
                            openCol = r > 0.54 ? timber * 0.85 : mix(vec3(0.640, 0.700, 0.780), vec3(0.740, 0.790, 0.840), smoothstep(1.2, 2.4, v));
                        } else {
                            float joint = step(fract(fu / 0.19), 0.10) * (1.0 - smoothstep(0.15, 0.5, px / 0.19));
                            band = timber * (1.0 - 0.12 * joint); lean = 0.60;
                        }
                    } else if (inBays && du < w * 0.5 - 0.16 && v > (entry ? 0.0 : rz) && v <= gt) {
                        opening = 1.0; lean = 0.70;
                        openCol = mix(vec3(0.640, 0.700, 0.780), vec3(0.740, 0.790, 0.840), smoothstep(0.5, gf - 0.9, v));
                        bool door = false;
                        bool frame = du > w * 0.5 - 0.23 || v > gt - 0.07 || (!entry && v < rz + 0.07);
                        if (shut && !down) openCol *= vec3(0.86, 0.87, 0.90);                                   // nobody in: the glass is darker
                        if (down) {
                            // shut for the night or the day: the rolling shutter, with a little of the shop's paint
                            float slat = step(fract(v / 0.11), 0.16) * (1.0 - smoothstep(0.02, 0.06, fwidth(v)));
                            openCol = mix(vec3(0.780, 0.780, 0.770), timber, 0.22) * (1.0 - 0.10 * slat); lean = 0.60; unlit = true;
                            openCol = shutterTag(openCol, fu, v, w, sh * 7.0 + bi * 13.0 + kind * 3.0);   // one in three tagged
                        } else if (entry) {
                            if (du < 0.80 && v < 2.56) door = du > 0.70 || v > 2.46 || v < 0.26 || du < 0.032;       // glazed door leaves, drawn firmly
                            else if (du >= 0.80 && v < rz) frame = true;                                    // riser beside the door
                        } else if (st < 0.5) {
                            // koshi: a lattice of slats over the lower half of the vitrine
                            float cov = mix(step(fract(fu / 0.13), 0.38), 0.38, smoothstep(0.25, 0.6, px / 0.13));
                            if (v < 1.45) openCol = mix(openCol, timber, cov);
                            else if (v < 1.51) frame = true;
                        } else if (st < 1.5) {
                            // the imposte a petits carreaux, as a shoji: paper panes in a thin grid
                            float tv = v - (gt - 0.69);
                            if (tv > 0.0 && tv < 0.05) frame = true;
                            else if (tv >= 0.05) {
                                float gx = abs(fract(fu / 0.31 + 0.5) - 0.5) * 0.31, gy = abs(tv - 0.335);
                                float cov = (gx < 0.013 || gy < 0.013) ? 1.0 - smoothstep(0.02, 0.06, px) : 0.0;
                                openCol = mix(washi, timber, cov); lean = 0.80;
                            }
                        } else if (st < 2.5) {
                            // brise-bise: the cafe half-curtain on its brass rail
                            if (v < 1.30) { openCol = washi * (0.975 + 0.025 * sin(fu * 38.0) * (1.0 - smoothstep(0.02, 0.06, px))); lean = 0.80; }
                            else if (v < 1.335) { openCol = vec3(0.800, 0.660, 0.400); lean = 0.80; }
                            // the menu, in a frame by the door
                            if (!jp && bi == ebi + 1.0 && fu > -w * 0.5 + 0.34 && fu < -w * 0.5 + 0.82 && v > 1.44 && v < 2.08) {
                                bool edge = fu < -w * 0.5 + 0.375 || fu > -w * 0.5 + 0.785 || v < 1.475 || v > 2.045;
                                openCol = edge ? timber : washi; lean = edge ? 0.60 : 0.85;
                            }
                        } else if (st > 4.5 && st < 5.5) {
                            // a cafe opens right up: tall folding leaves
                            if (abs(du - w / 6.0) < 0.022) frame = true;
                        } else if (st > 5.5 && st < 6.5) {
                            // a bar: warm dim glass, a strip of amber panes above, a brass rail
                            openCol = mix(openCol, vec3(0.800, 0.690, 0.480), 0.30) * 0.93;
                            float tv = v - (gt - 0.52);
                            if (tv > 0.0 && tv < 0.045) frame = true;
                            else if (tv >= 0.045) {
                                float gx = abs(fract(fu / 0.24 + 0.5) - 0.5) * 0.24;
                                openCol = mix(vec3(0.870, 0.690, 0.360), timber, gx < 0.012 ? 1.0 - smoothstep(0.02, 0.06, px) : 0.0); lean = 0.75;
                            }
                            if (abs(v - (rz + 0.42)) < 0.018) { openCol = vec3(0.800, 0.660, 0.400); lean = 0.80; }
                        } else if (st > 6.5) {
                            // fast food: glass to the ground and a row of lit menu panels
                            float pu = fract(fu / 0.62 + 0.5);
                            if (v > gt - 0.62 && v < gt - 0.16 && pu > 0.07 && pu < 0.93) { openCol = vec3(0.975, 0.930, 0.790); lean = 0.85; }
                        } else if (st > 2.5 && st < 3.5 && !entry) {
                            // the plain vitrine says what is behind it
                            float dv = v - rz - 0.07;                      // above the sill
                            if (food) {
                                // a food shop: crates of produce tilted up to the glass, in three rows
                                float cw = 0.50, cu = fract(fu / cw + 0.5), ci = floor(fu / cw + 0.5), row = floor(dv / 0.30);
                                if (dv > 0.0 && dv < 0.90) {
                                    float pk = mod(ci * 3.0 + row * 5.0 + sh, 4.0);
                                    vec3 fruit = pk < 0.5 ? vec3(0.560, 0.700, 0.400) : pk < 1.5 ? vec3(0.880, 0.480, 0.300) : pk < 2.5 ? vec3(0.930, 0.790, 0.380) : vec3(0.700, 0.360, 0.420);
                                    bool slat = cu < 0.06 || cu > 0.94 || fract(dv / 0.30) < 0.20;
                                    vec2 pip = fract(vec2(cu*7.0, dv/0.075))-0.5;
                                    fruit *= 1.0-0.24*smoothstep(0.37,0.52,length(pip));
                                    openCol = slat ? vec3(0.780, 0.640, 0.460) : fruit; lean = slat ? 0.62 : 0.58;
                                }
                            } else if (service) {
                                // an office or a service: the glass is frosted to eye height, with one clear line
                                if (dv > 0.0 && v < 1.62 && abs(v - 1.20) > 0.03) { openCol = vec3(0.900, 0.910, 0.905); lean = 0.78; }
                            } else if (plainShop) {
                                // a shop: a pale display step with a few things on it
                                if (dv > 0.0 && dv < 0.20) { openCol = washi; lean = 0.80; }
                                else if (dv >= 0.20) {
                                    float cw = 0.32, cu = (fract(fu / cw + 0.5) - 0.5) * cw, ci = floor(fu / cw + 0.5);
                                    float hh = 0.14 + 0.18 * fract(sin((ci + sh) * 12.9898) * 43758.5453);
                                    if (abs(cu) < 0.10 && dv < 0.20 + hh) { openCol = mod(ci + sh, 3.0) < 1.0 ? loud : mod(ci + sh, 3.0) < 2.0 ? timber : indigo; lean = 0.72; }
                                }
                            }
                        } else if (st > 3.5) {
                            // a closed shop: the rolling shutter is down
                            float slat = step(fract(v / 0.11), 0.16) * (1.0 - smoothstep(0.02, 0.06, fwidth(v)));
                            openCol = shutterTag(vec3(0.780, 0.780, 0.770) * (1.0 - 0.10 * slat), fu, v, w, sh * 7.0 + bi * 13.0 + 1.0); lean = 0.60;
                        }
                        if (!down && entry && du < 0.73 && v < 2.49) openCol *= vec3(0.82, 0.83, 0.87);         // the doorway is a little deeper
                        if (!down && !jp && st > 1.5 && st < 2.5 && entry && du < 0.70) {
                            // a restaurant keeps its half-curtain on the door, and its menu there if it has no other window
                            if (v < 1.30) { openCol = washi; lean = 0.80; }
                            else if (v < 1.335) { openCol = vec3(0.800, 0.660, 0.400); lean = 0.80; }
                            else if (sCount < 1.5 && fu < -0.13 && fu > -0.60 && v > 1.46 && v < 2.10) {
                                bool edge = fu > -0.16 || fu < -0.57 || v < 1.49 || v > 2.07;
                                openCol = edge ? timber : washi; lean = edge ? 0.60 : 0.85;
                            }
                        }
                        if (frame) { openCol = timber; lean = 0.60; unlit = timed; }
                        if (door) { openCol = (st > 6.5 ? loud : timber) * 0.80; lean = 0.78; unlit = timed; }
                        if (!down && entry && abs(du - 0.085) < 0.016 && v > 0.95 && v < 1.28) { openCol = vec3(0.800, 0.660, 0.400); lean = 0.85; }   // handles
                        // noren: a short split curtain hung in the doorway while the place is open
                        if (!shut && jp && entry && du < 0.78 && v > 1.48 && v < 2.44 && !(v < 2.24 && abs(du - 0.26) < 0.012)) {
                            openCol = length(vec2(fu, v - 1.98)) < 0.15 ? mark : cloth; lean = 0.85;
                        }
                        if (jp && entry && du < 0.88 && v >= 2.44 && v < 2.48) { openCol = timber * 0.8; lean = 0.70; }   // its rod
                    } else if (inBays && v <= gt) { band = timber * (v <= rz ? 0.92 : 1.0); lean = st > 6.5 ? 0.85 : 0.60; }   // stall riser and pilasters
                } else if (inBays && abs(fu) < (era > 5.5 ? w * 0.5 - 0.22 : ww) && v > (era > 5.5 ? 0.90 : 1.05) && v < gf - 0.60) {
                    opening = 1.0;
                    openCol = glass;
                    trim = 0.0;
                } else if (inBays && abs(fu) < ww + 0.09 && v > 0.95 && v <= 1.05) trim = 0.35;
            }
        }
        // a door drawn by hand (config/doors.yaml) stands in this wall: it takes the place of whatever the rule put
        // under it. The rule's openings that its frame would meet were left out above, whole; what still runs under
        // it (a string course, the bands of the stone) stops at the frame.
        float pxd = fwidth(vUv0.x);
        for (int di = 0; di < 4; di++) {
            vec4 dS = uDoorS[di], dAt = uDoorAt[di];
            if (dS.x <= 0.0 || dot(n.xz, dAt.zw) < 0.75) continue;
            vec2 rel = vWorld.xz - dAt.xy;
            if (abs(dot(rel, dAt.zw)) > 1.5) continue;
            vec2 dp = vec2(dot(rel, vec2(-dAt.w, dAt.z)), vUv0.y);
            if (abs(dp.x) > dS.x + 1.1 || dp.y > dS.y + 1.3) continue;
            float gO = 0.0, gT = 0.0, gDL = decoLean, gL = -1.0, gV = 0.0;
            vec3 gC = openCol, gD = vec3(0.0);
            bool gU = false;
            if (gateDraw(dp, dS, uDoorL[di], pxd, gO, gC, gT, gD, gDL, gL, gU, gV)) {
                opening = gO; openCol = gC; trim = gT; deco = gD; decoLean = gDL; lean = gL; unlit = gU; over = gV;
                band = vec3(0.0); spotLight = -1.0; boxLit = 0.0;
            }
        }
        // a timber-framed house drawn by hand (config/houses.yaml) stands in this wall: over the rule's ground floor, its
        // beam, its storeys of timber and its windows, and on the gable the export stands on its eave
        for (int hn = 0; hn < 4; hn++) {
            vec4 hS = uHouseS[hn], hA = uHouseAt[hn];
            if (hS.x <= 0.0 || uHouseL[hn].y > 9.5 || dot(n.xz, hA.zw) < 0.75) continue;
            vec2 rel = vWorld.xz - hA.xy;
            float along = dot(rel, vec2(-hA.w, hA.z));
            if (abs(dot(rel, hA.zw)) > 1.5 || abs(along) > hS.x) continue;
            float hp, ht;
            vec3 hc = houseFront(vec2(along, vUv0.y), hS, uHouseL[hn], mod(vUv1.y, 128.0), fwidth(vUv0.x), hp, ht);
            if (hp < 0.5) continue;
            trim = ht; band = vec3(0.0); spotLight = -1.0; boxLit = 0.0; over = 0.0; lean = -1.0;
            if (hp < 1.5) { opening = 0.0; deco = hc; decoLean = 0.95; }
            else if (hp < 2.5) { opening = 1.0; openCol = hc; lean = 0.80; unlit = false; }
            else { opening = 2.0; openCol = hc; lean = 0.85; unlit = true; }
        }
        // far away the openings sink into the wall wash rather than flicker
        float keep = 1.0 - 0.6 * smoothstep(60.0, 220.0, vDepth);
        openCol = mix(vec3(0.86, 0.85, 0.84), openCol, keep);
        trim *= 1.0 - smoothstep(40.0, 120.0, vDepth);
        if (opening > 0.5) id += 1.0;
    }

    // ---- the leaves of a gate that stands open (config/doors.yaml, open: true), folded back flat against the walls of
    // its passage just inside the mouth. Those walls are party walls of the building the passage is cut through.
    if (wall) {
        for (int di = 0; di < 4; di++) {
            vec4 dS = uDoorS[di], dAt = uDoorAt[di], dL = uDoorL[di];
            if (dS.x <= 0.0 || !gateBit(dL.w, 128.0) || dL.y > 4.5) continue;
            vec2 tt = vec2(-dAt.w, dAt.z), rel = vWorld.xz - dAt.xy;
            if (abs(dot(n.xz, tt)) < 0.75) continue;
            float depth = -dot(rel, dAt.zw), along = dot(rel, tt);
            bool two = dS.x >= 0.75;
            float lw = two ? dS.x - 0.04 : 2.0 * dS.x - 0.06, lh = gateSpring(dS.x, dS.y, dS.z) - 0.25;
            if ((!two && along < 0.0) || abs(abs(along) - dS.x) > 0.25 || depth < 0.08 || depth > 0.08 + lw || vUv0.y < 0.0 || vUv0.y > lh) continue;
            float lt;
            vec3 lc = gateLeaf(vec2(depth - 0.08, vUv0.y), lw, lh, dL, fwidth(depth), lt);
            if (opening < 0.5) id += 1.0;
            opening = 2.0; openCol = lc; lean = 0.90; unlit = true; trim = lt; deco = vec3(0.0); band = vec3(0.0);
        }
    }

    // ---- a church (Saint-Ambroise): its walls say what they are in the alpha, and each wall has its own
    // coordinates: vUv0 = metres along it and above its foot, vUv1 = its length and height.
    if (wall && vColor.a > 0.41 && vColor.a < 0.60) {
        float code = floor(vColor.a * 255.0 + 0.5);
        float U = vUv1.x, H = vUv1.y, u = vUv0.x, v = vUv0.y;
        vec3 glassC = vec3(0.470, 0.540, 0.690);                 // deep, quiet glass
        float px = fwidth(u);
        if (code < 115.0) {
            // a round-headed window in each bay
            float nb = max(1.0, floor(U / 5.6 + 0.5)), w = U / nb;
            float fu = (fract(u / w) - 0.5) * w;
            float hw = min(0.85, w * 0.20), sill = 0.30 * H, spring = 0.70 * H;
            if (v > sill && abs(fu) < hw && (v < spring || length(vec2(fu, v - spring)) < hw)) { opening = 1.0; openCol = glassC; }
            else if (H - v < 0.55 && H - v > 0.25) trim = 0.4;
        } else if (code < 125.0) {
            // a gable: the rose, and under it (where the wall is tall) three lancets
            vec2 c = vec2(u - U * 0.5, v - (H < 12.0 ? 0.50 : 0.64) * H);
            float R = min(U * 0.22, 3.2), r = length(c);
            if (r < R) {
                opening = 1.0;
                float spoke = abs(fract(atan(c.y, c.x) * 12.0 / 6.2832) - 0.5) * 6.2832 / 12.0 * r;   // distance to the nearest of 12 spokes
                bool stone = r > R - 0.22 || (r > 0.42 * R && r < 0.50 * R) || r < 0.14 * R || (r > 0.5 * R && spoke < 0.07 && px < 0.14);
                openCol = stone ? vec3(0.900, 0.880, 0.820) : glassC;
            } else if (H > 12.0) {
                float fu = abs(c.x) < 1.0 ? c.x : abs(c.x) - 2.3;
                float top = (abs(c.x) < 1.0 ? 0.40 : 0.36) * H;
                if (abs(c.x) < 3.2 && abs(fu) < 0.55 && v > 0.16 * H && (v < top || length(vec2(fu, v - top)) < 0.55)) { opening = 1.0; openCol = glassC; }
            }
        } else if (code < 135.0) {
            // a tower face: a window half way up, a pair of louvred belfry openings, string courses
            float fu = u - U * 0.5;
            float bf = abs(fu) - U * 0.17, bw = U * 0.085;
            if (abs(bf) < bw && v > 0.70 * H && (v < 0.89 * H || length(vec2(bf, v - 0.89 * H)) < bw)) {
                opening = 1.0;
                openCol = vec3(0.400, 0.430, 0.520) * (1.0 - 0.18 * step(fract(v / 0.45), 0.3) * (1.0 - smoothstep(0.03, 0.10, fwidth(v))));
            } else if (abs(fu) < U * 0.07 && v > 0.36 * H && (v < 0.50 * H || length(vec2(fu, v - 0.50 * H)) < U * 0.07)) { opening = 1.0; openCol = glassC; }
            else if (abs(v - 0.30 * H) < 0.15 || abs(v - 0.64 * H) < 0.15 || H - v < 0.5) trim = 0.4;
        } else if (code > 145.0) {
            // a railway station. A fan wall (148) is the front of a pavilion that closes a train hall: an arcade of
            // round-arched doors, and over it one great half-round window, its bars set like the spokes of a wheel.
            // A glazed wall (150) is tall round-headed bays of glass in iron bars from the pavement up, between piers.
            vec3 iron = vec3(0.300, 0.330, 0.380), pale = vec3(0.900, 0.880, 0.820), doorC = vec3(0.330, 0.370, 0.450);
            float fine = 1.0 - smoothstep(0.05, 0.20, px);
            if (code > 151.0) {
                // a curtain wall (152): all glass from the pavement to the top, clear and light, in a pale frame of
                // uprights about 3 m apart and rails about 2.4 m apart; darker behind the doors at its foot
                vec3 clear = vec3(0.770, 0.850, 0.890), frameC = vec3(0.960, 0.960, 0.945);
                float cw = U / max(1.0, floor(U / 3.0 + 0.5)), ch = H / max(1.0, floor(H / 2.4 + 0.5));
                float du = abs(fract(u / cw + 0.5) - 0.5) * cw, dv = abs(fract(v / ch + 0.5) - 0.5) * ch;
                bool frame = du < 0.075 || dv < 0.06;
                opening = 1.0; lean = 0.92;
                openCol = frame ? mix(clear, frameC, max(fine, 0.35)) : (v < ch ? mix(clear, doorC, 0.30) : clear);
                unlit = frame;
            } else if (code < 149.0) {
                float gs = 0.38 * H;                                  // the string course over the arcade
                float nb = max(1.0, floor(U / 5.2 + 0.5)), w = U / nb;
                float fu = (fract(u / w) - 0.5) * w;
                float hw = min(0.32 * w, 1.7), spring = gs - hw - 1.0;
                vec2 c = vec2(u - 0.5 * U, v - 0.47 * H);
                float R = min(0.46 * U, 0.50 * H), r = length(c);
                if (U > 6.0 && c.y > 0.0 && r < R) {
                    opening = 1.0;
                    float spoke = abs(fract(atan(c.y, c.x) * 12.0 / 3.14159) - 0.5) * 3.14159 / 12.0 * r;
                    bool stone = r > R - 0.34 || c.y < 0.26 || abs(r - 0.34 * R) < 0.13 || (r > 0.34 * R && abs(r - 0.67 * R) < 0.10);
                    bool bar = r > 0.34 * R && spoke < 0.10 && px < 0.25;
                    openCol = stone ? pale : (bar ? mix(glassC, pale, fine) : glassC);
                } else if (U > 3.0 && abs(fu) < hw && (v < spring || length(vec2(fu, v - spring)) < hw)) {
                    opening = 2.0;                                    // a door of glass and iron, a bar across at the springing
                    openCol = abs(v - spring) < 0.09 || abs(fu) < 0.05 ? iron : doorC;
                } else if (abs(v - gs) < 0.20 || (H - v < 0.55 && H - v > 0.22)) trim = 0.4;
                else if (U > 6.0 && c.y > -0.2 && r < R + 0.45) trim = 0.3;                                   // the moulding round the window
                else if (v < gs - 0.3 && v > 0.9 && fract(v / 0.62) < 0.09) trim = 0.16 * fine;               // coursed stone below
            } else {
                float nb = max(1.0, floor(U / max(0.56 * H, 3.6) + 0.5)), w = U / nb;
                float fu = (fract(u / w) - 0.5) * w;
                float hw = min(0.37 * w, 0.44 * H), spring = 0.91 * H - hw;
                float d = v < spring ? abs(fu) : length(vec2(fu, v - spring));
                if (U > 2.5 && d < hw) {
                    opening = 1.0;
                    float cell = max(1.0, hw / 3.5);
                    bool frame = d > hw - 0.18 || abs(v - spring) < 0.11 || abs(v - 3.3) < 0.09;
                    bool bar = v < spring ? (abs(fract(fu / cell + 0.5) - 0.5) * cell < 0.045 || abs(fract(v / (1.5 * cell)) - 0.5) * 1.5 * cell < 0.045)
                                          : (abs(fract(atan(v - spring, fu) * 8.0 / 3.14159) - 0.5) * 3.14159 / 8.0 * d < 0.05 || abs(d - 0.5 * hw) < 0.05);
                    openCol = frame ? iron : (bar && px < 0.2 ? mix(glassC, iron, fine) : (v < 3.3 ? doorC : glassC));
                } else if (H - v < 0.5 && H - v > 0.2) trim = 0.4;
                else if (U > 2.5 && d < hw + 0.32 && d > hw + 0.14) trim = 0.25 * fine;
            }
        } else if (code > 141.0) {
            // a town hall: two tall floors under a cornice, laid out in bays of about 4.7 m. An arcade wall (142)
            // has a round-arched door with an iron gate in each bay and a tall arched window over it; a civic
            // wall (144) has a plain window on each floor. Heights go with the wall's own height.
            bool arcade = code < 143.0;
            float margin = arcade ? 0.8 : 0.0;
            float nb = max(1.0, floor((U - 2.0 * margin) / 4.7 + 0.5)), w = (U - 2.0 * margin) / nb;
            float bu = (u - margin) / w;
            float fu = (fract(bu) - 0.5) * w;
            float gs = 0.455 * H;                                 // the string course over the ground floor
            float fine = 1.0 - smoothstep(0.03, 0.12, fwidth(v));
            if (bu > 0.0 && bu < nb && U > 3.0) {
                if (arcade) {
                    float hw = min(0.35 * w, 1.75), spring = 0.29 * H;
                    float hw2 = min(0.22 * w, 1.1), sill = 0.535 * H, spring2 = 0.71 * H;
                    if (abs(fu) < hw && (v < spring || length(vec2(fu, v - spring)) < hw)) {
                        opening = 2.0;                            // the gate: dark iron, a rail across it, bars near to
                        openCol = vec3(0.250, 0.280, 0.330);
                        if (abs(v - 0.245 * H) < 0.10) openCol = vec3(0.420, 0.440, 0.480);
                        else if (v < 0.245 * H && abs(fract(fu / 0.24) - 0.5) < 0.16) openCol *= 1.0 + 0.30 * (1.0 - smoothstep(0.03, 0.10, px));
                    } else if (abs(fu) < hw2 && v > sill && (v < spring2 || length(vec2(fu, v - spring2)) < hw2)) { opening = 1.0; openCol = glassC; }
                    else if (abs(fu) < hw2 + 0.5 && abs(v - 0.845 * H) < 0.09) trim = 0.4;                     // the hood over the window
                    else if (abs(fu) < hw + 0.28 && (v < spring ? abs(fu) > hw + 0.14 : length(vec2(fu, v - spring)) < hw + 0.28 && length(vec2(fu, v - spring)) > hw + 0.14)) trim = 0.25 * fine;
                } else {
                    if (abs(fu) < 0.70 && v > 0.125 * H && v < 0.375 * H) { opening = 1.0; openCol = glassC * (abs(fract(fu / 0.28) - 0.5) < 0.12 ? 1.0 - 0.25 * (1.0 - smoothstep(0.03, 0.10, px)) : 1.0); }
                    else if (abs(fu) < 0.65 && v > 0.53 * H && v < 0.69 * H) { opening = 1.0; openCol = glassC; }
                    else if (abs(fu) < 1.05 && abs(v - 0.745 * H) < 0.09) trim = 0.4;                          // the hood over it
                    else if (abs(fu) < 0.85 && (abs(v - 0.52 * H) < 0.07 || abs(v - 0.118 * H) < 0.06)) trim = 0.35;   // sills
                }
            }
            if (opening < 0.5 && trim < 0.01) {
                if (abs(v - gs) < 0.17) trim = 0.4;
                else if (abs(v - 0.90 * H) < 0.07 || (H - v < 0.5 && H - v > 0.22)) trim = 0.4;               // the beam and the cornice
                else if (v < gs - 0.3 && v > 0.9 && fract(v / 0.62) < 0.09) trim = 0.16 * fine;               // coursed stone below
            }
        } else {
            // the porch: three open arches, the middle one wider, and a cornice
            float fu = u - U * 0.5;
            float side = abs(fu) - U * 0.31;
            float f = abs(fu) < U * 0.16 ? fu : side, hw = abs(fu) < U * 0.16 ? 2.3 : 1.7, spring = abs(fu) < U * 0.16 ? 5.6 : 4.9;
            if (abs(f) < hw && (v < spring || length(vec2(f, v - spring)) < hw)) { opening = 1.0; openCol = vec3(0.420, 0.440, 0.540); }
            else if (H - v < 0.6 && H - v > 0.25) trim = 0.4;
        }
        float keep = 1.0 - 0.6 * smoothstep(80.0, 240.0, vDepth);
        openCol = mix(vec3(0.86, 0.85, 0.84), openCol, keep);
        lean = 0.78;
        if (opening > 0.5) id += 1.0;
    }

    if (uLook < 0.5) {
        // plain grey-box shading, for comparison
        col = vec3(0.80) * (0.50 + 0.50 * (ndl * 0.5 + 0.5));
    } else {
        vec3 base;
        vec2 wuv;
        if (wall) {
            base = era > 0.5 ? eraWall(era, h1) : wallColour(mod(h1, 5.0));
            base *= 1.0 + (h2 / 255.0 - 0.5) * 0.05;          // a building keeps its own slight tint
            wuv = vUv0 + vec2(h1 * 0.37, h2 * 0.21);
        } else if (cls < 1.5) {
            base = era > 5.5 ? vec3(0.800, 0.805, 0.790)                           // since 1940 a flat roof: gravel, a pale membrane
                 : era > 0.5 && era < 1.5 && mod(h1, 3.0) < 1.0 ? vec3(0.830, 0.640, 0.540)   // an old house still under tiles, one in three
                 : vec3(0.640, 0.700, 0.760);                                   // blue-grey zinc
            wuv = vWorld.xz;
        } else if (cls < 2.5) {
            base = vColor.a > 0.89 ? vec3(0.800, 0.822, 0.850)      // roadway: cooler grey wash
                 : vColor.a > 0.63 ? vec3(0.965, 0.960, 0.940)      // white paint of a crossing
                 : vec3(0.790, 0.845, 0.800);                       // cycle track: the same wash leaning green
            if (h1 > 0.5) base = paving(h1, h2, vWorld.xz);
            wuv = vWorld.xz;
        } else if (cls < 3.5) {
            base = vec3(0.912, 0.892, 0.858);                 // pavement: light warm grey wash
            if (h1 > 0.5) base = paving(h1, h2, vWorld.xz);
            wuv = vWorld.xz;
        } else if (cls < 4.5) {
            base = cover < 0.5 ? vec3(0.905, 0.895, 0.835)    // courtyards and other ground
                 : cover < 1.5 ? vec3(0.740, 0.840, 0.600)    // grass
                 : cover < 2.5 ? vec3(0.610, 0.740, 0.560)    // planting: shrubs, beds, hedges
                 : cover < 3.5 ? vec3(0.930, 0.885, 0.770)    // gravel and stabilised sand
                 : cover < 4.5 ? vec3(0.640, 0.790, 0.880)    // water
                 : cover < 5.5 ? vec3(0.880, 0.720, 0.620)    // play surface
                 : vec3(0.745, 0.715, 0.690);                 // the ballast of a railway
            if (h1 > 0.5 && cover < 0.5) base = paving(h1, h2, vWorld.xz);
            wuv = vWorld.xz * (cover > 0.5 && cover < 2.5 ? 2.2 : 1.0);
        } else if (cls < 5.5) {
            base = vec3(0.840, 0.825, 0.790);                 // kerb stone
            wuv = vWorld.xz;
        } else if (crown) {
            float k = mod(h1, 3.0);                           // foliage: three related greens, one per tree
            base = k < 0.5 ? vec3(0.700, 0.790, 0.600) : k < 1.5 ? vec3(0.640, 0.760, 0.620) : vec3(0.760, 0.800, 0.570);
            base *= 1.0 + (h2 / 255.0 - 0.5) * 0.08;
            if (uSeason.x > 0.0) {
                // autumn: gold, amber and rust, a tree in six still green
                float a = fract(h2 * 0.371 + h1 * 0.113);
                vec3 leaf = a < 0.36 ? vec3(0.930, 0.760, 0.360) : a < 0.70 ? vec3(0.890, 0.600, 0.320) : vec3(0.820, 0.470, 0.330);
                base = mix(base, leaf, 0.88 * uSeason.x * step(0.16, fract(h1 * 0.731 + h2 * 0.217)));
            }
            // winter: brown-grey twigs over the pale haze of the crown seen from afar
            if (uSeason.y > 0.5) base = mix(vec3(0.800, 0.790, 0.815), vec3(0.560, 0.510, 0.500), twig);
            wuv = vWorld.xz + vWorld.y * 0.7 + vec2(h1, h2);
        } else if (prop) {
            float hpx = max(fwidth(vUv0.x), fwidth(vUv0.y));
            base = letter ? (vColor.a > 0.8804 ? vec3(0.250, 0.360, 0.600)     // lettering: blue, green or red (a front drawn by hand),
                             : vColor.a > 0.8765 ? vec3(0.220, 0.470, 0.320)
                             : vColor.a > 0.8725 ? vec3(0.680, 0.180, 0.160)
                             : vColor.a > 0.86 ? vec3(0.300, 0.310, 0.400) : vec3(vColor.a > 0.84 ? vec3(0.900, 0.740, 0.380) : vec3(0.975, 0.960, 0.915)))   // dark, gilt or pale
                 : graffiti ? handPaint(h1, 0.0, vUv0, hpx)
                 : handPart ? (vColor.a > 0.652 ? handGlass(h1, vUv0, hpx) : handPaint(h1, h2, vUv0, hpx))   // a shop front drawn by hand
                 : vColor.a < 0.135 ? vec3(0.330, 0.340, 0.400)   // tyres, saddles: ink blue-grey
                 : vColor.a < 0.18 ? vec3(0.470, 0.560, 0.520)    // painted metal: grey-green
                 : vColor.a < 0.235 ? vec3(0.400, 0.470, 0.440)   // a statue's bronze, gone green: lighter than ink, so that its form shows
                 : vColor.a < 0.265 ? vec3(0.520, 0.570, 0.660)   // the glass of a window in a hand-built landmark
                 : vColor.a < 0.295 ? vec3(0.800, 0.560, 0.440)   // roof tiles
                 : vColor.a < 0.345 ? vec3(0.760, 0.640, 0.500)   // wood
                 : vColor.a < 0.39 ? vec3(0.250, 0.330, 0.560)    // enamel blue: a street plaque, a navy blind
                 : vColor.a < 0.42 ? vec3(0.480, 0.640, 0.500)    // green paint
                 : vColor.a < 0.45 ? vec3(0.940, 0.810, 0.500)    // yellow paint
                 : vColor.a < 0.55 ? vec3(0.830, 0.870, 0.880)    // glass, stone, signs: pale blue-grey
                 : vColor.a < 0.595 ? vec3(0.660, 0.780, 0.570)   // planting on a roof garden
                 : vColor.a < 0.71 ? vec3(0.860, 0.380, 0.260)    // red glass of a lamp
                 : vColor.a < 0.76 ? carPaint(h1)                 // parked car: one of seven muted paints
                 : vColor.a < 0.775 ? clothPaint(h1)              // a walker's coat: one of twelve
                 : vec3(0.930, 0.830, 0.450);                     // yellow enamel of a sign
            wuv = vWorld.xz * 3.0 + vWorld.y;
            if (graffiti && gOp < 0.999) {
                // thinned paint: where the paper's grain and blotches rise, less of it took
                vec2 gq = vec2(vWorld.x + vWorld.z, vWorld.y);
                float take = gOp * (1.0 + 0.55 * (texture2D(uPaper, gq * 0.35).g - 0.5) + 0.45 * (texture2D(uPaper, gq * 1.9 + 0.3).b - 0.5));
                base = mix(vec3(0.935, 0.915, 0.865), base, clamp(take, 0.0, 1.0));
            }
        } else {
            base = vec3(0.740, 0.690, 0.640);                 // trunk: warm grey-brown
            wuv = vWorld.xy * 2.0 + vec2(h1, h2);
        }

        // uneven wash: low-frequency blotches, and pigment pooling towards the edges of a wall
        float blotch = texture2D(uPaper, wuv * 0.021).g;
        float blotch2 = texture2D(uPaper, wuv * 0.083 + 0.37).b;
        float density = 0.86 + 0.36 * (blotch - 0.5) + 0.16 * (blotch2 - 0.5);
        if (wall) {
            float e = min(min(vUv0.x, vUv1.x - vUv0.x), min(vUv0.y + 0.6, mod(vUv1.y, 128.0) - vUv0.y));
            float pool = 1.0 - smoothstep(0.0, 0.7 + 1.6 * blotch2, e);
            density += 0.30 * pool;
            // baked ambient: the foot of a wall sits in a cool shadow wash
            float foot = exp(-max(vUv0.y, 0.0) / 1.3);
            base *= mix(vec3(1.0), SHADOW, 0.45 * foot);
            // calm: every colour on a facade is its wall colour leaning towards glass, paint or shadow
            if (deco.r > 0.0 && opening < 0.5) base = mix(base, deco, decoLean);
            if (band.r > 0.0) base = mix(base, band, lean < 0.0 ? 0.45 : lean);
            if (opening > 0.5) { base = mix(base, openCol, lean >= 0.0 ? lean : opening > 1.5 ? 0.55 : 0.70); density = 0.80 + 0.30 * (blotch - 0.5); }
            base *= mix(vec3(1.0), vec3(0.62, 0.65, 0.80), 0.75 * trim);
        }
        // rain: paving and roadway darken and cool, and puddles on them show the sky
        float pud = 0.0;
        if (uSeason.w > 0.0 && cls > 1.5 && cls < 5.5 && cover < 0.5) {
            base *= mix(vec3(1.0), vec3(0.78, 0.83, 0.91), uSeason.w);
            pud = cls < 3.5 ? uSeason.w * smoothstep(0.61, 0.64, texture2D(uPaper, vWorld.xz * 0.019 + 0.2).a) : 0.0;
            base = mix(base, uSkyRef, 0.85 * pud);
            density = mix(density, 1.0, 0.5 * uSeason.w);
        }
        // snow lies on whatever faces up, as bare paper; traffic keeps the carriageway half clear
        if (uSeason.z > 0.0 && !wall) {
            float cov = uSeason.z * smoothstep(0.30, 0.75, n.y) * (0.75 + 0.5 * blotch);
            if (cls > 1.5 && cls < 2.5) cov *= 0.35 + 0.5 * blotch2;
            base = mix(base, vec3(1.0), clamp(cov, 0.0, 1.0));
        }
        // thin wash = more paper showing; a dense wash deepens past the base colour
        col = mix(vec3(1.0), base, density);
        if (uDebug > 0.5) col = vec3(fract(vUv0.x / 5.0), fract(vUv0.y / 3.0), wall ? vUv1.y / 30.0 : 0.0);

        // daylight: faces turned away take the cool shadow wash
        // (the ground is evenly lit, except that a low sun only grazes it)
        float lit = building || tree ? smoothstep(-0.25, 0.55, ndl) : mix(1.0, 0.45 + 0.55 * smoothstep(0.0, 0.35, ndl), uSun.w);
        // the sun's shadows: a building's reaches up to a height read from above, a step out from the wall;
        // a tree's lies on the ground and climbs the foot of a wall
        float thrown = 0.0;
        if (uSun.w > 0.0) {
            vec2 suv = (vWorld.xz + n.xz * 1.6 - uShadeBox.xy) * uShadeBox.zw;
            thrown = smoothstep(-0.3, 0.9, texture2D(uShade, suv - suv.yx * uShear.xy + uShear.zw).r - vWorld.y - (wall ? 0.0 : building ? 1.5 : 0.0));
            float leaf = texture2D(uTreeShade, suv).r * (wall ? exp(-max(vUv0.y, 0.0) / 2.5) : building || tree ? 0.0 : 1.0);
            thrown = max(thrown, 0.8 * leaf) * uSun.w;
        }
        vec3 shadeCol = mix(SHADOW, CAST, uSun.w);
        float light = lit * (1.0 - thrown);
        if (crown) {
            // a crown is a loose wash: a little denser and cooler underneath, thinning to paper where the light falls
            float shade = (0.5 * lit + 0.5 * smoothstep(-0.9, 0.3, n.y)) * (1.0 - 0.7 * thrown);
            col = mix(col, vec3(1.0), 0.28 * smoothstep(0.2, 0.9, ndl) * (1.0 - thrown));
            col *= mix(shadeCol, vec3(1.0), 0.45 + 0.55 * shade);
        } else {
            col *= mix(shadeCol, vec3(1.0), 0.20 + 0.80 * light);
        }
        // sunlight is a little warm; on the ground a low sun leaves less of it
        col *= mix(vec3(1.0), uSunTint, uSun.w * (building || tree ? light : smoothstep(0.0, 0.35, ndl) * (1.0 - thrown)));

        // the hour: unlit surfaces take its wash; under a lamp the colour comes back, warm
        float lamp = 0.0;
        if (uGlow > 0.0) {
            lamp = texture2D(uLights, (vWorld.xz - uLightBox.xy) * uLightBox.zw).r;
            lamp *= wall ? exp(-max(vUv0.y, 0.0) / 5.0) : cls < 1.5 ? 0.0 : crown ? 0.6 : 1.0;
            lamp = clamp(lamp * uGlow * (1.0 + 0.25 * pud) * (1.0 - 0.5 * uSun.w), 0.0, 1.0);   // lamps count for less while the sun is still up
        }
        // a floodlit monument: projectors at its foot wash its own walls from the ground to the top, a little less
        // high up and on its roofs, and spill on the ground round it. A house beside it stays dark.
        float flood = 0.0;
        if (uFloodOn > 0.0) {
            float f = texture2D(uFloods, (vWorld.xz - uLightBox.xy) * uLightBox.zw).r, own = smoothstep(0.42, 0.62, f);
            flood = building ? (era < 0.5 ? own * (wall ? mix(1.0, 0.74, smoothstep(4.0, 46.0, vUv0.y)) : 0.62) : 0.0)
                  : prop ? own : crown ? 0.35 * f : cls > 1.5 ? 0.6 * f : 0.0;
            flood *= uFloodOn * (0.93 + 0.07 * blotch);
        }
        vec3 day = col;
        col *= mix(uAmbient, mix(vec3(1.0, 0.87, 0.64), vec3(1.0, 0.925, 0.75), step(lamp, flood)), max(lamp, flood));
        if (prop) col = mix(col, vec3(0.93, 0.80, 0.56), 0.36 * flood);           // bronze and iron are dark by day: under the projectors they show
        if (prop && vColor.a > 0.775 && vColor.a < 0.79) col = mix(col, day * vec3(1.0, 0.95, 0.8), 0.8 * flood);   // gilding answers the light
        col = mix(col, vec3(1.0, 0.92, 0.72), 0.30 * pud * lamp);       // a puddle under a lamp shines
        if (uGlow > 0.0) {
            if (spotLight > 0.0) col = mix(col, day * vec3(1.16,1.06,0.90), uGlow * spotLight);
            // a lit window, a shopfront left on, the glass of a street lamp
            if (wall && opening > 0.5 && opening < 1.5 && !unlit && wseed < (lean >= 0.0 ? 0.55 : uHome)) {
                col = mix(col, vec3(1.0, 0.86, 0.56) * (0.86 + 0.28 * blotch), uGlow * windowLight);
                col = mix(col, vec3(0.170, 0.165, 0.230), over * uGlow);      // a railing in front of the light: dark against it
            }
            if (prop && vColor.a > 0.5 && vColor.a < 0.55) col = mix(col, vec3(1.0, 0.97, 0.82), uGlow);
            // the glass of a front drawn by hand: lit while the place is open (clear glass warm, frosted glass and lace pale)
            if (handPart && vColor.a > 0.652 && h1 < 2.5 && !shut) col = mix(col, h1 < 0.5 ? vec3(1.0, 0.86, 0.56) * (0.86 + 0.28 * blotch) : vec3(1.0, 0.95, 0.82), 0.9 * uGlow);
            // signs keep their daytime colour: a shop's name and, where the shop is lit, its fascia; the enamel
            // sign of a métro entrance; the red lamps of an Art Nouveau one
            if ((letter && !shut) || (prop && vColor.a > 0.79 && vColor.a < 0.81)) col = mix(col, day, uGlow);
            if (prop && vColor.a > 0.67 && vColor.a < 0.71) col = mix(col, vec3(1.0, 0.62, 0.42), uGlow);
            if (wall && band.r > 0.0 && opening < 0.5 && wseed < 0.55) col = mix(col, boxLit > 0.5 ? vec3(1.0, 0.935, 0.760) : day, (boxLit > 0.5 ? 0.95 : 0.8) * uGlow);
        }
    }

    float d = clamp(vDepth / uFar, 0.0, 1.0) * 65535.0;
    float hi = floor(d / 256.0);
    pcFragColor0 = vec4(col, id / 255.0);
    pcFragColor1 = vec4(octEncode(normalize(vNormalV)), hi / 255.0, (d - hi * 256.0) / 255.0);
}`;

const quadVS = /* glsl */ `
attribute vec3 aPosition;
varying vec2 vUv;
void main(void) {
    vUv = aPosition.xy * 0.5 + 0.5;
    gl_Position = vec4(aPosition.xy, 0.5, 1.0);
}`;

const quadFS = /* glsl */ `
uniform sampler2D uColor;
uniform sampler2D uGeom;
uniform sampler2D uPaper;
uniform vec4 uScreen;     // width, height, 1/width, 1/height
uniform vec2 uProj;       // tan(half fov) horizontally and vertically
uniform float uFar;
uniform float uLook;
uniform float uLine;      // ink line half-width in pixels
uniform float uGraffiti;
uniform float uFadeEnd;
uniform vec3 uSkyLow;     // the sky's wash near the horizon and overhead: white (bare paper) on a clear day
uniform vec3 uSkyHigh;
uniform vec4 uFx;         // x rain, y falling snow, z stars and moon, w seconds
uniform mat3 uCamRot;     // the camera's axes in the world, to tell which part of the sky a pixel shows
uniform vec4 uMoon;       // where the moon stands (a direction), and its phase: 0 new, 0.5 full
uniform vec4 uSun;        // the direction to the sun, and how far it is out
uniform vec3 uSunTint;
uniform vec3 uAmbient;
uniform vec3 uCloud;      // how much of the sky the clouds take, and how far they have drifted
varying vec2 vUv;

const vec3 PAPER = vec3(${PAPER.join(', ')});
const vec3 INK = vec3(0.235, 0.270, 0.365);          // warm blue-grey, never black
const vec3 SHADOW = vec3(0.76, 0.78, 0.93);

float depthOf(vec4 g, float id) {
    return id < 0.002 ? uFar * 8.0 : (g.z * 65280.0 + g.w * 255.0) / 65535.0 * uFar;
}
vec3 normalOf(vec4 g) {
    vec2 e = g.xy * 2.0 - 1.0;
    vec3 n = vec3(e, 1.0 - abs(e.x) - abs(e.y));
    float t = max(-n.z, 0.0);
    n.x += n.x >= 0.0 ? -t : t;
    n.y += n.y >= 0.0 ? -t : t;
    return normalize(n);
}
vec3 viewPos(vec2 uv, float d) {
    return vec3((uv * 2.0 - 1.0) * uProj * d, -d);
}

void main(void) {
    vec4 c = texture2D(uColor, vUv);
    if (uLook < 0.5) {
        pcFragColor0 = vec4(c.a < 0.002 ? vec3(0.80, 0.84, 0.88) : c.rgb, 1.0);
        return;
    }
    vec2 px = uScreen.zw;
    vec2 paperUv = vUv * uScreen.xy / 384.0;
    vec4 grain = texture2D(uPaper, paperUv);
    vec4 field = texture2D(uPaper, vUv * vec2(uScreen.x / uScreen.y, 1.0) * 1.7);   // slow, screen-anchored

    vec4 g = texture2D(uGeom, vUv);
    float dc = depthOf(g, c.a);

    // ---- ink: edges sampled through a wobble field, so lines waver but stand still with the camera
    vec4 field2 = texture2D(uPaper, vUv * vec2(uScreen.x / uScreen.y, 1.0) * 7.3 + 0.41);
    vec2 wob = ((field.ba - 0.5) * 4.0 + (field2.ab - 0.5) * 2.2) * uLine * px;
    float lw = uLine * (0.70 + 0.75 * field.g);
    vec2 uvw = vUv + wob;
    vec4 c0 = texture2D(uColor, uvw);
    vec4 g0 = texture2D(uGeom, uvw);
    float d0 = depthOf(g0, c0.a);
    vec3 n0 = normalOf(g0);
    float eDepth = 0.0, eNormal = 0.0, eId = 0.0, dNear = d0;
    float inv0 = 1.0 / d0;
    float lapX = -2.0 * inv0, lapY = -2.0 * inv0;
    for (int i = 0; i < 4; i++) {
        vec2 o = i == 0 ? vec2(lw, 0.0) : i == 1 ? vec2(-lw, 0.0) : i == 2 ? vec2(0.0, lw) : vec2(0.0, -lw);
        vec2 uv = uvw + o * px;
        vec4 ci = texture2D(uColor, uv);
        vec4 gi = texture2D(uGeom, uv);
        float di = depthOf(gi, ci.a);
        if (i < 2) lapX += 1.0 / di; else lapY += 1.0 / di;
        dNear = min(dNear, di);
        if (ci.a > 0.002 && c0.a > 0.002) eNormal = max(eNormal, 1.0 - dot(n0, normalOf(gi)));
        if (abs(ci.a - c0.a) > 0.002) {
            // outlines between flat ground classes are fine detail: let them go at a distance
            bool fine = ci.a > 0.002 && c0.a > 0.002 && ci.a < 0.061 && c0.a < 0.061;
            // a window or door against its own wall: ids one apart, the lower one even
            float lo = floor(min(ci.a, c0.a) * 255.0 + 0.5), hi = floor(max(ci.a, c0.a) * 255.0 + 0.5);
            bool openingEdge = lo > 15.5 && hi - lo < 1.5 && mod(lo, 2.0) < 0.5;
            // graffiti (id 254) has no ink of its own between its colours, and a line round it as faint as it is
            float gEdge = hi > 253.5 ? (lo > 253.5 ? 0.0 : 0.6 * min(uGraffiti, 1.0)) : 1.0;
            eId = max(eId, fine ? 1.0 - smoothstep(25.0, 70.0, min(di, d0))
                         : openingEdge ? 0.55 * (1.0 - smoothstep(14.0, 50.0, min(di, d0))) : gEdge);
        }
    }
    // 1/depth is linear across a plane in screen space, so its second difference is zero on any
    // flat surface however steeply it is seen, and jumps at a depth step
    eDepth = smoothstep(0.035, 0.11, (abs(lapX) + abs(lapY)) * d0);
    eNormal = smoothstep(0.12, 0.45, eNormal);
    float ink = max(max(eDepth, eNormal), eId);
    ink *= 1.0 - smoothstep(uFadeEnd * 0.62, uFadeEnd, dNear);
    ink *= 0.62 + 0.38 * grain.r;                    // dry line on grained paper

    // ---- wash
    vec3 sky = mix(uSkyLow, uSkyHigh, smoothstep(0.30, 0.95, vUv.y)) * (0.97 + 0.06 * field.b);
    if (c.a < 0.002 && (uFx.z > 0.0 || uSun.w > 0.0 || uCloud.x > 0.0)) {
      // the sky is fixed to the world: turn, and the stars, the moon, the sun and the clouds stay where they are
      vec3 dir = normalize(uCamRot * vec3((vUv * 2.0 - 1.0) * uProj, -1.0));
      if (uFx.z > 0.0) {
        float el = asin(clamp(dir.y, -1.0, 1.0));
        if (el > 0.03) {
            // stars: the sky in rows of equal height, each cut into squarish cells, a star in one out of four
            float rows = 44.0, row = floor(el / 1.5708 * rows);
            float n = max(4.0, floor(4.0 * rows * cos((row + 0.5) / rows * 1.5708)));
            vec2 sq = vec2(atan(dir.x, dir.z) / 6.2832 * n, el / 1.5708 * rows);
            vec2 cell = vec2(floor(sq.x), row);
            vec2 hs = fract(sin(vec2(dot(cell, vec2(127.1, 311.7)), dot(cell, vec2(269.5, 183.3)))) * 43758.5453);
            float away = length(fract(sq) - 0.5 - (hs - 0.5) * 0.6) * 1.5708 / rows;       // radians from the star
            float size = max(2.0 * uProj.y / uScreen.y, 0.0016) * (0.9 + 1.4 * hs.y);       // a pixel or two, more on a dense screen
            float star = step(0.74, hs.x) * (1.0 - smoothstep(size * 0.6, size * 1.4, away));
            star *= (0.45 + 0.55 * hs.y) * (0.72 + 0.28 * sin(uFx.w * (1.0 + 3.0 * hs.y) + hs.x * 40.0));   // some faint, all with a slow twinkle
            sky = mix(sky, vec3(1.0), 0.85 * uFx.z * star * smoothstep(0.03, 0.25, el));
        }
        // the moon: bare paper where it is lit, a breath lighter than the sky where it is not, a pale ring of wash round it
        vec3 md = normalize(uMoon.xyz);
        float R = 0.036, ang = acos(clamp(dot(dir, md), -1.0, 1.0));
        if (ang < R * 7.0) {
            vec3 right = normalize(cross(md, vec3(0.0, 1.0, 0.0)));                          // to the right as one looks at it
            vec2 mq = vec2(dot(dir, right), dot(dir, cross(right, md))) / R;
            float disc = 1.0 - smoothstep(0.93, 1.03, length(mq));
            float k = cos(6.2832 * uMoon.w), edge = k * sqrt(max(1.0 - mq.y * mq.y, 0.0));
            float lit = uMoon.w < 0.5 ? smoothstep(edge - 0.07, edge + 0.07, mq.x) : 1.0 - smoothstep(-edge - 0.07, -edge + 0.07, mq.x);
            float full = 0.5 - 0.5 * k;                                                      // how much of it is lit
            sky = mix(sky, vec3(1.0), uFx.z * 0.20 * full * exp(-ang / R * 0.55));
            sky = mix(sky, vec3(1.0, 0.99, 0.94), uFx.z * disc * (0.10 + 0.86 * lit));
        }
      }
      if (uCloud.x > 0.0 && dir.y > 0.02) {
        // clouds: the sky's wash left out, in soft shapes that drift; a flat layer overhead, crowding towards the horizon
        vec2 p = dir.xz / (dir.y + 0.12);
        float puff = 0.62 * texture2D(uPaper, p * 0.26 + uCloud.yz).g + 0.38 * texture2D(uPaper, p * 0.78 + 3.0 * uCloud.yz).b;
        float edge = mix(0.74, 0.30, uCloud.x);
        float cover = smoothstep(edge, edge + 0.13, puff) * smoothstep(0.02, 0.16, dir.y);
        vec3 cloud = mix(sky, vec3(1.0), 0.80) * mix(vec3(1.0), uAmbient, 0.55);
        cloud *= mix(vec3(1.0), vec3(0.90, 0.91, 0.96), smoothstep(edge + 0.16, edge + 0.42, puff));   // a little grey where it is thick
        sky = mix(sky, cloud, cover);
      }
      if (uSun.w > 0.0) {
        // the sun: a pale yellow wash by day, orange when it is low
        float R = 0.045, ang = acos(clamp(dot(dir, uSun.xyz), -1.0, 1.0));
        vec3 gold = uSunTint * uSunTint * vec3(1.0, 0.97, 0.80);
        sky = mix(sky, gold, uSun.w * (0.9 * (1.0 - smoothstep(R * 0.9, R * 1.06, ang)) + 0.30 * exp(-ang / R * 0.6)));
      }
    }
    vec3 wash = c.a < 0.002 ? sky : c.rgb;
    if (c.a > 0.002) {
        // screen-space ambient term: recesses and corners take the cool shadow wash
        vec3 p = viewPos(vUv, dc);
        vec3 n = normalOf(g);
        float occ = 0.0;
        float rpx = clamp(1.1 / dc / uProj.y * 0.5 * uScreen.y, 3.0, 90.0);
        float phase = grain.a * 6.2832;
        for (int i = 0; i < 6; i++) {
            float a = phase + float(i) * 2.39996;
            vec2 uv = vUv + vec2(cos(a), sin(a)) * rpx * (0.35 + 0.65 * float(i) / 5.0) * px;
            vec4 ci = texture2D(uColor, uv);
            if (ci.a < 0.002) continue;
            vec3 v = viewPos(uv, depthOf(texture2D(uGeom, uv), ci.a)) - p;
            float l2 = dot(v, v) + 1e-4;
            occ += max(dot(n, v) * inversesqrt(l2) - 0.12, 0.0) / (1.0 + l2 * 0.5);
        }
        float ao = clamp(occ / 6.0 * 2.6, 0.0, 1.0);
        wash *= mix(vec3(1.0), SHADOW, ao);
        // pigment pools against the ink line
        wash *= 1.0 - 0.07 * ink;
    }
    // fade to paper with distance, complete at uFadeEnd
    float fade = smoothstep(uFadeEnd * 0.42, uFadeEnd, dc);
    // the wash thins out near the edges of the view, unevenly, like a study left open on the sheet
    vec2 q = abs(vUv * 2.0 - 1.0);
    float rim = pow(pow(q.x, 4.0) + pow(q.y, 4.0), 0.25) + (field.g - 0.5) * 0.16;
    float thin = smoothstep(0.86, 1.07, rim) * 0.9;
    wash = mix(wash, mix(sky, vec3(1.0), thin), max(fade, thin));
    ink *= 1.0 - 0.6 * smoothstep(0.95, 1.10, rim);

    vec3 paper = PAPER * (0.955 + 0.075 * grain.r) * (0.985 + 0.03 * grain.g);
    // paper grain shows through the wash: pigment sits more thinly on the tooth of the paper
    wash = mix(wash, vec3(1.0), (grain.r - 0.5) * 0.10);
    vec3 outc = mix(paper * wash, INK * (0.9 + 0.2 * grain.r), clamp(ink, 0.0, 1.0) * 0.86);
    float aspect = uScreen.x / uScreen.y;
    if (uFx.x > 0.0) {
        // rain: short slanting strokes lifted out of the wash, a third of the columns at a time, running down the sheet
        float rx = vUv.x * aspect * 70.0 + vUv.y * 7.0, col0 = floor(rx);
        float ry = vUv.y * 2.4 + uFx.w * 2.6 + fract(sin(col0 * 91.7) * 43758.5453) * 9.0;
        float pick = fract(sin(dot(vec2(col0, floor(ry)), vec2(127.1, 311.7))) * 43758.5453);
        float stroke = step(0.66, pick) * (1.0 - smoothstep(0.05, 0.16, abs(fract(rx) - 0.5)))
                     * smoothstep(0.0, 0.25, fract(ry)) * (1.0 - smoothstep(0.45, 0.75, fract(ry)));
        outc = mix(outc, paper * mix(sky, vec3(1.0), 0.6), stroke * 0.42 * uFx.x);
    }
    if (uFx.y > 0.0) {
        // snow: two sheets of soft flakes, the nearer larger and faster, swaying as they fall
        float fl = 0.0;
        for (int i = 0; i < 2; i++) {
            vec2 gq = vUv * vec2(aspect, 1.0) * (i == 0 ? 8.0 : 14.0)
                    + vec2(sin(uFx.w * 0.6 + float(i) * 2.0 + vUv.y * 3.0) * 0.25, uFx.w * (i == 0 ? 0.85 : 0.55));
            vec2 cell = floor(gq), f = fract(gq) - 0.5;
            vec2 hs = fract(sin(vec2(dot(cell, vec2(127.1, 311.7)), dot(cell, vec2(269.5, 183.3)))) * 43758.5453);
            fl = max(fl, step(0.40, hs.x) * (1.0 - smoothstep(0.035, 0.085, length(f - (hs - 0.5) * 0.7))));
        }
        outc = mix(outc, paper, fl * 0.92 * uFx.y);
    }
    pcFragColor0 = vec4(outc, 1.0);
}`;

// ---------------------------------------------------------------- paper texture

function mulberry(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Periodic value noise: `cells` lattice cells per tile, smooth interpolation, values 0..1. */
function tileNoise(size: number, cells: number, seed: number): Float32Array {
  const rnd = mulberry(seed);
  const lat = new Float32Array(cells * cells).map(() => rnd());
  const out = new Float32Array(size * size);
  const s = (t: number) => t * t * (3 - 2 * t);
  for (let y = 0; y < size; y++) {
    const fy = (y / size) * cells, y0 = Math.floor(fy), ty = s(fy - y0);
    for (let x = 0; x < size; x++) {
      const fx = (x / size) * cells, x0 = Math.floor(fx), tx = s(fx - x0);
      const a = lat[(y0 % cells) * cells + (x0 % cells)], b = lat[(y0 % cells) * cells + ((x0 + 1) % cells)];
      const c = lat[((y0 + 1) % cells) * cells + (x0 % cells)], d = lat[((y0 + 1) % cells) * cells + ((x0 + 1) % cells)];
      out[y * size + x] = (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty;
    }
  }
  return out;
}

/** Tiling RGBA texture: r = fine paper grain, g/b/a = three independent low-frequency fields. */
export function createPaperTexture(device: pc.GraphicsDevice): pc.Texture {
  const size = 256;
  const mix = (parts: [number, number, number][]) => {
    const out = new Float32Array(size * size);
    let total = 0;
    for (const [cells, weight, seed] of parts) {
      const n = tileNoise(size, cells, seed);
      for (let i = 0; i < out.length; i++) out[i] += n[i] * weight;
      total += weight;
    }
    return out.map((v) => v / total);
  };
  const stretch = (a: Float32Array) => {
    let lo = Infinity, hi = -Infinity;
    for (const v of a) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    return a.map((v) => (v - lo) / (hi - lo));
  };
  const fine = stretch(mix([[128, 1.0, 11], [64, 0.9, 12], [32, 0.6, 13], [12, 0.35, 14]]));
  const g = stretch(mix([[3, 1.0, 21], [7, 0.55, 22], [15, 0.25, 23]]));
  const b = stretch(mix([[4, 1.0, 31], [9, 0.5, 32], [19, 0.2, 33]]));
  const a = stretch(mix([[5, 1.0, 41], [11, 0.5, 42]]));
  const data = new Uint8Array(size * size * 4);
  for (let i = 0; i < size * size; i++) {
    data[i * 4] = fine[i] * 255;
    data[i * 4 + 1] = g[i] * 255;
    data[i * 4 + 2] = b[i] * 255;
    data[i * 4 + 3] = a[i] * 255;
  }
  return new pc.Texture(device, {
    name: 'paper', width: size, height: size, format: pc.PIXELFORMAT_RGBA8, mipmaps: true,
    addressU: pc.ADDRESS_REPEAT, addressV: pc.ADDRESS_REPEAT,
    minFilter: pc.FILTER_LINEAR_MIPMAP_LINEAR, magFilter: pc.FILTER_LINEAR, levels: [data],
  });
}

// The shop-sign alphabet (data/lettering.json: lines and arcs) as a distance field, one cell per letter.
type Lettering = { grid: number; cell: number; origin: number; half: number; glyphs: { c: string; w: number; strokes: number[][][] }[] };

function createGlyphTexture(device: pc.GraphicsDevice, font: Lettering | null): pc.Texture {
  const px = 64, size = font ? font.grid * px : 4;
  const data = new Uint8Array(size * size * 4);
  if (font) {
    font.glyphs.forEach((g, gi) => {
      const cx = (gi % font.grid) * px, cy = Math.floor(gi / font.grid) * px;
      const segs: number[][] = [];
      for (const s of g.strokes) for (let i = 0; i + 1 < s.length; i++) segs.push([s[i][0], s[i][1], s[i + 1][0], s[i + 1][1]]);
      for (let j = 0; j < px; j++) {
        for (let i = 0; i < px; i++) {
          const x = ((i + 0.5) / px) * font.cell - font.origin, y = ((j + 0.5) / px) * font.cell - font.origin;
          let best = 1e9;
          for (const [ax, ay, bx, by] of segs) {
            const dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
            const t = l2 > 0 ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l2)) : 0;
            const ex = x - ax - t * dx, ey = y - ay - t * dy;
            best = Math.min(best, ex * ex + ey * ey);
          }
          // 1 on the stroke's centre line, 0.74 at its edge (font.half), 0 from a quarter capital height away
          const v = Math.max(0, 1 - (Math.sqrt(best) / font.half) * 0.26) * 255;
          const k = ((cy + j) * size + cx + i) * 4;
          data[k] = data[k + 1] = data[k + 2] = v; data[k + 3] = 255;
        }
      }
    });
  }
  return new pc.Texture(device, {
    name: 'glyphs', width: size, height: size, format: pc.PIXELFORMAT_RGBA8, mipmaps: false,
    addressU: pc.ADDRESS_CLAMP_TO_EDGE, addressV: pc.ADDRESS_CLAMP_TO_EDGE,
    minFilter: pc.FILTER_LINEAR, magFilter: pc.FILTER_LINEAR, levels: [data],
  });
}

// ---------------------------------------------------------------- pass setup

/** A door drawn by hand, as pipeline/doors.py sets it into its wall; with kind "house", a house front (pipeline/houses.py). */
export interface Door { id: string; name: string; kind?: string; x: number; y: number; nx: number; ny: number; s: number[]; l: number[] }

export class Look {
  readonly meshMaterial: pc.ShaderMaterial;
  readonly fullScreenPasses = 1;
  enabled = true;
  private quadMaterial: pc.ShaderMaterial;
  private target: pc.RenderTarget | null = null;
  private paper: pc.Texture;

  /** Give the look the shop-sign alphabet; until then no lettering shows. */
  /** The doors drawn by hand (doors.json): the shader is told of the four that stand nearest. */
  private doors: Door[] = [];
  private houses: Door[] = [];
  private doorsKey = '';
  private housesKey = '';
  setDoors(doors: Door[]): void {
    this.doors = doors.filter((d) => d.kind !== 'house');
    this.houses = doors.filter((d) => d.kind === 'house');
    this.doorsKey = '?'; this.housesKey = '?';
  }
  /** Tell the shader of the four doors and the four house fronts drawn by hand that stand nearest (x, y). */
  doorsNear(x: number, y: number): void {
    // a house front or a row counts from its nearer end, a door from its middle
    const pick = (list: Door[], wide = false) => list.map((d) => ({ d, r: Math.max(0, Math.hypot(d.x - x, d.y - y) - (wide ? d.s[0] : 0)) }))
      .filter((v) => v.r < 150).sort((a, b) => a.r - b.r).slice(0, 4);
    const send = (near: { d: Door }[], names: string[]) => {
      const at = new Float32Array(16), s = new Float32Array(16), l = new Float32Array(16);
      near.forEach(({ d }, i) => { at.set([d.x, -d.y, d.nx, -d.ny], i * 4); s.set(d.s, i * 4); l.set(d.l, i * 4); });
      this.meshMaterial.setParameter(names[0], at);
      this.meshMaterial.setParameter(names[1], s);
      this.meshMaterial.setParameter(names[2], l);
    };
    const doors = pick(this.doors), houses = pick(this.houses, true);
    const key = doors.map((v) => v.d.id).join(','), hkey = houses.map((v) => v.d.id).join(',');
    if (key !== this.doorsKey) { this.doorsKey = key; send(doors, ['uDoorAt[0]', 'uDoorS[0]', 'uDoorL[0]']); }
    if (hkey !== this.housesKey) { this.housesKey = hkey; send(houses, ['uHouseAt[0]', 'uHouseS[0]', 'uHouseL[0]']); }
  }

  setLettering(font: unknown): void {
    this.meshMaterial.setParameter('uGlyphs', createGlyphTexture(this.app.graphicsDevice, font as Lettering));
  }

  constructor(private app: pc.AppBase, private sceneCamera: pc.Entity) {
    const device = app.graphicsDevice;
    this.paper = createPaperTexture(device);

    this.meshMaterial = new pc.ShaderMaterial({
      uniqueName: 'popincourt-mesh',
      vertexGLSL: meshVS,
      fragmentGLSL: meshFS,
      attributes: {
        aPosition: pc.SEMANTIC_POSITION, aNormal: pc.SEMANTIC_NORMAL, aColor: pc.SEMANTIC_COLOR,
        aUv0: pc.SEMANTIC_TEXCOORD0, aUv1: pc.SEMANTIC_TEXCOORD1,
      },
    });
    this.meshMaterial.setParameter('uPaper', this.paper);
    this.meshMaterial.setParameter('uStock', tradeTable(device));
    this.meshMaterial.setParameter('uGlyphs', createGlyphTexture(device, null));
    this.meshMaterial.setParameter('uFar', FAR);
    this.meshMaterial.setParameter('uHours', this.paper);       // until hours.ts gives the table: no hours kept
    this.meshMaterial.setParameter('uHoursRows', 0);
    this.meshMaterial.setParameter('uRow0', 0);                 // each cell sets its own (world.ts)
    this.meshMaterial.setParameter('uFront', [-1, 0]);          // shopfronts by the rule
    for (const k of ['uDoorAt[0]', 'uDoorS[0]', 'uDoorL[0]', 'uHouseAt[0]', 'uHouseS[0]', 'uHouseL[0]']) this.meshMaterial.setParameter(k, new Float32Array(16));   // no door or house front by hand near
    this.meshMaterial.update();

    this.quadMaterial = new pc.ShaderMaterial({
      uniqueName: 'popincourt-composite',
      vertexGLSL: quadVS,
      fragmentGLSL: quadFS,
      attributes: { aPosition: pc.SEMANTIC_POSITION },
    });
    this.quadMaterial.depthTest = false;
    this.quadMaterial.depthWrite = false;
    this.quadMaterial.cull = pc.CULLFACE_NONE;
    this.quadMaterial.setParameter('uPaper', this.paper);
    this.quadMaterial.setParameter('uFar', FAR);
    this.quadMaterial.setParameter('uFadeEnd', FADE_END);

    // full-screen quad on its own layer, drawn by a second camera straight to the back buffer
    const layer = new pc.Layer({ name: 'Composite' });
    app.scene.layers.push(layer);
    const mesh = new pc.Mesh(device);
    mesh.setPositions([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]);
    mesh.setIndices([0, 1, 2, 0, 2, 3]);
    mesh.update();
    const instance = new pc.MeshInstance(mesh, this.quadMaterial);
    instance.cull = false;
    const quad = new pc.Entity('composite-quad');
    quad.addComponent('render', { type: 'asset', layers: [layer.id], castShadows: false });
    quad.render!.meshInstances = [instance];
    app.root.addChild(quad);

    const cam = new pc.Entity('composite-camera');
    cam.addComponent('camera', { layers: [layer.id], priority: 10, clearColorBuffer: false, clearDepthBuffer: false });
    app.root.addChild(cam);

    this.setEnabled(true);
    this.resize();
  }

  setEnabled(on: boolean) {
    this.enabled = on;
    this.app.graphicsDevice.scope.resolve('uLook').setValue(on ? 1 : 0);
    this.app.graphicsDevice.scope.resolve('uDebug').setValue(new URLSearchParams(location.search).has('debug') ? 1 : 0);
    // ?graffiti=0.6 thins every work of graffiti to 0.6 of its own opacity, 0 hides them all (config/graffiti.yaml sets each's)
    const g = new URLSearchParams(location.search).get('graffiti');
    this.app.graphicsDevice.scope.resolve('uGraffiti').setValue(g === null || isNaN(parseFloat(g)) ? 1 : Math.max(0, Math.min(1.5, parseFloat(g))));
  }

  /** (Re)create the two colour targets at the current back-buffer size. */
  resize() {
    const device = this.app.graphicsDevice;
    const w = Math.max(1, device.width), h = Math.max(1, device.height);
    if (this.target && this.target.width === w && this.target.height === h) return;
    if (this.target) {
      const old = this.target;
      old.destroyTextureBuffers();
      old.destroy();
    }
    const make = (name: string, filter: number) => new pc.Texture(device, {
      name, width: w, height: h, format: pc.PIXELFORMAT_RGBA8, mipmaps: false,
      addressU: pc.ADDRESS_CLAMP_TO_EDGE, addressV: pc.ADDRESS_CLAMP_TO_EDGE, minFilter: filter, magFilter: filter,
    });
    const colour = make('look-colour', pc.FILTER_NEAREST);
    const geom = make('look-geom', pc.FILTER_NEAREST);
    this.target = new pc.RenderTarget({ name: 'look-target', colorBuffers: [colour, geom], depth: true, samples: 1 });
    this.sceneCamera.camera!.renderTarget = this.target;
    this.quadMaterial.setParameter('uColor', colour);
    this.quadMaterial.setParameter('uGeom', geom);
    this.quadMaterial.setParameter('uScreen', [w, h, 1 / w, 1 / h]);
    // ink line about 1/700 of the short side: ~1.6 px on a 1170 px wide phone screen
    this.quadMaterial.setParameter('uLine', Math.max(0.8, Math.min(w, h) / 720));
    // the field of view is held on the short side of the screen, so portrait phones are not tunnel-visioned
    const cam = this.sceneCamera.camera!;
    cam.horizontalFov = w < h;
    const tanShort = Math.tan((cam.fov * Math.PI) / 360);
    this.quadMaterial.setParameter('uProj', w < h ? [tanShort, tanShort * (h / w)] : [tanShort * (w / h), tanShort]);
    this.quadMaterial.update();
  }
}
