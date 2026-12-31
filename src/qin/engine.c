/*
 * The moving parts of the qin: seven strings, two hands, one wooden body.
 *
 * Read docs/physics.md first. In short:
 *
 *   - Every string is a sum of about 150 standing waves ("partials"). A partial left
 *     alone only turns and fades, so each one is a pair (q, p) rotated by a fixed angle.
 *     No accuracy is lost however long the string rings.
 *   - Nails, fingertips and the board push on a string at one place. Those contacts are
 *     stiff, so a touched string takes two fine steps per sample; a free one takes one.
 *   - The wood and the air inside it are about 100 coupled modes, turned the same way.
 *     Strings pull on it through bridge and tail, and it moves the string ends back.
 *   - The output is not sound yet. It is the force on the wood, mixed into CHANNELS
 *     streams that instrument.py sends to the microphones.
 *
 * Portable C with GCC/Clang vector extensions. instrument.py fills the tables by name.
 */
#include <math.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

#define STRINGS 7
#define LANES 16
#define PV 12                     /* vectors of string partials: 192 */
#define WV 7                      /* vectors of wood and air modes: 112 */
#define RIM 35                    /* force inputs at the ends: 7 x (up, across, along) + 7 x (up, across) */
#define RIM_SHAPES 16             /* the few common movements those 35 places really make */
#define CHANNELS 16
#define BOARD 97                  /* places along the board where wood motion is tabulated */
#define NEAR 48                   /* places where a bare string may hit the board */
#define GRID 4481                 /* finger places tabulated along a string */
#define GRID_STEP .00025f
#define FINE 2                    /* fine steps per sample while something touches a string */
#define HOLD 16                   /* samples per row of hand motion */
#define LOOK 16                   /* samples between looks at which part of the board is close */
#define STRETCH 14                /* longitudinal waves per string */
#define MAX_PLUCKS 4              /* nails on one string at the same moment */
#define ROUGH 4096                /* points of the roughness profile */

#define LENGTH 1.12f              /* metres, bridge to tail */
#define NEGLIGIBLE_STRETCH 3e-8f  /* sum of squared slopes below which tension is constant */
#define LOUD_STRETCH 1.5e-5f      /* above this the waves along the string can be heard */
#define SILENT_PARTIAL 2e-5f      /* newtons at the bridge */

typedef float V __attribute__((vector_size(64)));
typedef float V8 __attribute__((vector_size(32), may_alias));
typedef float V4 __attribute__((vector_size(16), may_alias));

typedef struct {
    /* fixed by the instrument */
    V k[PV];                      /* wave number */
    V turn_cos[2][2][PV];         /* [0 free, 1 fine][0 up, 1 across] */
    V turn_sin[2][2][PV];
    V push_q[2][PV], push_p[2][PV]; /* answer to a unit force during one fine step, [up, across] */
    V end_kick[PV];               /* answer to a moving string end */
    V bend[PV];                   /* extra turn per newton of extra tension */
    V near_shape[NEAR][PV];
    float near_give[NEAR];        /* how far the string itself gives per newton there */
    float near_cross[NEAR][NEAR];
    float stretch[STRETCH][4];    /* resonator: two feedback terms, input, output */
    float tension, stiffness, thickness, scale, winding, reach;
    int partials;

    /* moving */
    V q[2][PV], p[2][PV];
    int alive;                    /* vectors of partials still worth turning */
    float slope;                  /* sum of squared slopes, sets the extra tension */
    float bridge[2], tail[2];
    float wave[STRETCH][2];
    int wave_left;
    int near[NEAR], nears;

    /* the pressing finger */
    V pad[PV], soft[PV];
    float place, pad_give, soft_give, cross_give, anchor;
    int resting;
} String;

typedef struct {
    V turn_cos[WV], turn_sin[WV], rate_re[WV], rate_im[WV];
    V out_re[RIM_SHAPES][WV], out_im[RIM_SHAPES][WV], in_re[RIM_SHAPES][WV], in_im[RIM_SHAPES][WV];
    V rim[RIM];                   /* the 35 places as mixtures of RIM_SHAPES */
    float rim_of[RIM_SHAPES][3 * LANES]; /* the same, turned round */
    V board_out_re[STRINGS][BOARD][WV], board_out_im[STRINGS][BOARD][WV];
    V board_in_re[STRINGS][BOARD][WV], board_in_im[STRINGS][BOARD][WV];
    V near_out_re[STRINGS][NEAR][WV], near_out_im[STRINGS][NEAR][WV]; /* the same at the places in near_x */
    V near_rate_re[STRINGS][NEAR][WV], near_rate_im[STRINGS][NEAR][WV];
    V near_in_re[STRINGS][NEAR][WV], near_in_im[STRINGS][NEAR][WV];
    float near_give[STRINGS][NEAR];
    V re[WV], im[WV];
    int shapes;
} Wood;

typedef struct {
    float x, tip, stiffness, damping, friction, mass, arm, arm_damping, rough, width, side;
} Nail;

typedef struct {
    int string, start, rows;      /* start in samples, rows of path */
    Nail nail;
    const float *path;            /* rows x (across, down, lean) */
} Pluck;

typedef struct {
    float at[2], speed[2], load[2], travelled, last[2], give;
    int prepared;
    V shape[PV];
} NailState;

typedef struct {
    String string[STRINGS];
    Wood wood;
    V mix[RIM + BOARD / 2 + 1];   /* forces to output channels */
    V *pad_grid[STRINGS], *soft_grid[STRINGS];
    float near_x[NEAR], near_gap[NEAR];
    float rough[ROUGH];
} Engine;

/* ---- tables by name ------------------------------------------------------------------ */

typedef struct { const char *name; size_t offset, bytes; } Field;
#define STRING(f) {#f, offsetof(String, f), sizeof(((String *)0)->f)}
#define WOOD(f) {"wood." #f, offsetof(Engine, wood.f), sizeof(((Engine *)0)->wood.f)}
#define ENGINE(f) {"engine." #f, offsetof(Engine, f), sizeof(((Engine *)0)->f)}
static const Field STRING_FIELDS[] = {
    STRING(k), STRING(turn_cos), STRING(turn_sin), STRING(push_q), STRING(push_p), STRING(end_kick), STRING(bend),
    STRING(near_shape), STRING(near_give), STRING(near_cross), STRING(stretch), STRING(tension), STRING(stiffness),
    STRING(thickness), STRING(scale), STRING(winding), STRING(reach), {0}};
static const Field ENGINE_FIELDS[] = {
    WOOD(turn_cos), WOOD(turn_sin), WOOD(rate_re), WOOD(rate_im), WOOD(out_re), WOOD(out_im), WOOD(in_re), WOOD(in_im),
    WOOD(rim), WOOD(rim_of), WOOD(near_out_re), WOOD(near_out_im), WOOD(near_rate_re), WOOD(near_rate_im), WOOD(near_in_re),
    WOOD(near_in_im), WOOD(near_give), WOOD(board_out_re), WOOD(board_out_im), WOOD(board_in_re), WOOD(board_in_im),
    ENGINE(mix), ENGINE(near_x), ENGINE(near_gap), ENGINE(rough), {0}};

Engine *engine_new(void) {
    Engine *e = aligned_alloc(64, (sizeof(Engine) + 63) / 64 * 64);
    if (e) memset(e, 0, sizeof *e);
    return e;
}

void engine_free(Engine *e) {
    if (!e) return;
    for (int s = 0; s < STRINGS; s++) { free(e->pad_grid[s]); free(e->soft_grid[s]); }
    free(e);
}

/* Returns the number of floats the field holds; copies only when `count` matches it. -1: no such field. */
int engine_put(Engine *e, const char *name, int s, const float *value, int count) {
    for (const Field *f = s < 0 ? ENGINE_FIELDS : STRING_FIELDS; f->name; f++) {
        if (strcmp(f->name, name)) continue;
        int size = (int)(f->bytes / sizeof(float));
        if (size == count) memcpy((s < 0 ? (char *)e : (char *)&e->string[s]) + f->offset, value, f->bytes);
        return size;
    }
    return -1;
}

int engine_put_grid(Engine *e, int s, int soft, const float *value) {
    V **slot = soft ? &e->soft_grid[s] : &e->pad_grid[s];
    if (!*slot) *slot = aligned_alloc(64, sizeof(V) * PV * GRID);
    if (!*slot) return -1;
    memcpy(*slot, value, sizeof(V) * PV * GRID);
    return 0;
}

void engine_partials(Engine *e, int s, int partials) { e->string[s].partials = partials; }
void engine_shapes(Engine *e, int shapes) { e->wood.shapes = shapes; }

/* ---- small helpers -------------------------------------------------------------------- */

static inline float sum(V v) {
    V8 a = *(V8 *)&v + *((V8 *)&v + 1);
    V4 b = *(V4 *)&a + *((V4 *)&a + 1);
    return b[0] + b[1] + b[2] + b[3];
}
static inline V load(const float *x) { V v; memcpy(&v, x, sizeof v); return v; }
static inline V all(float x) { return x - (V){0}; }
static inline float mix(float a, float b, float t) { return a + (b - a) * t; }
static inline float clip(float x, float lo, float hi) { return x < lo ? lo : x > hi ? hi : x; }

/* At the far end every second partial has the opposite sign. */
static const V FAR = {1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 1, -1};

static float roughness(const Engine *e, float steps) {
    float f = floorf(steps);
    int i = (int)f & (ROUGH - 1);
    return mix(e->rough[i], e->rough[(i + 1) & (ROUGH - 1)], steps - f);
}

static int vectors(const String *s) { return (s->partials + LANES - 1) / LANES; }

/* Newtons of extra tension while the string is bent; never more than the string itself carries. */
static float stretched(const String *s) {
    float extra = s->stiffness * s->slope * .25f;
    return s->slope <= NEGLIGIBLE_STRETCH ? 0 : extra < s->tension ? extra : s->tension;
}

/* ---- a string nobody touches ---------------------------------------------------------- */

static void ring(String *s, int plane, float end_bridge, float end_tail, float extra, float *slope) {
    V *q = s->q[plane], *p = s->p[plane];
    const V *c = s->turn_cos[0][plane], *w = s->turn_sin[0][plane];
    V end = end_bridge + end_tail * FAR, slopes = {0}, squares = {0};
    for (int i = 0; i < s->alive; i++) {
        V p0 = p[i] - s->end_kick[i] * end;
        V a = c[i] * q[i] - w[i] * p0, b = w[i] * q[i] + c[i] * p0;
        if (extra != 0) { V g = extra * s->bend[i]; a -= g * b; b += g * a; }
        q[i] = a; p[i] = b;
        V d = s->k[i] * a;
        slopes += d;
        if (slope) squares += d * d;
    }
    s->bridge[plane] = sum(slopes);
    s->tail[plane] = sum(slopes * FAR);
    if (slope) *slope += sum(squares);
}

/* Forget partials that nobody can hear any more. */
static void prune(String *s) {
    int n = vectors(s) < s->alive ? vectors(s) : s->alive;
    for (; n > 2; n--) {
        float loudest = 0;
        for (int plane = 0; plane < 2; plane++)
            for (int j = 0; j < LANES; j++) {
                float a = s->k[n - 1][j] * (fabsf(s->q[plane][n - 1][j]) + fabsf(s->p[plane][n - 1][j]));
                loudest = a > loudest ? a : loudest;
            }
        if (loudest * s->tension > SILENT_PARTIAL) break;
    }
    for (int plane = 0; plane < 2; plane++)
        for (int i = n; i < s->alive; i++) s->q[plane][i] = s->p[plane][i] = (V){0};
    s->alive = n;
}

/* Which places of the board could this string reach before we look again? */
static void look_at_board(const Engine *e, String *s, float rate) {
    const float ahead = 1.2f * LOOK / rate * sqrtf(s->tension * s->scale * LENGTH / 2); /* time x wave speed */
    s->nears = 0;
    if (s->slope <= s->reach) return;
    for (int g = 0; g < NEAR; g++) {
        float x = e->near_x[g], gap = e->near_gap[g];
        if (s->slope * x * (LENGTH - x) / 2 <= gap * gap) continue;  /* no shape this flat gets there */
        V y = {0}, fall = {0};
        for (int i = 0; i < s->alive; i++) {
            y += s->near_shape[g][i] * s->q[0][i];
            fall += s->near_shape[g][i] * s->k[i] * s->p[0][i];
        }
        float down = ahead * sum(fall);
        if (sum(y) - (down > 0 ? down : 0) > -gap + 3e-4f) continue;
        s->near[s->nears++] = g;
    }
}

/* ---- the wood at one place of the board ------------------------------------------------ */

typedef struct { float y, speed, give; } WoodAt;

static WoodAt wood_near(const Wood *w, int s, int g) {
    V y = {0}, speed = {0};
    for (int n = 0; n < WV; n++) {
        y += w->near_out_re[s][g][n] * w->re[n] - w->near_out_im[s][g][n] * w->im[n];
        speed += w->near_rate_re[s][g][n] * w->re[n] - w->near_rate_im[s][g][n] * w->im[n];
    }
    return (WoodAt){sum(y), sum(speed), w->near_give[s][g]};
}

static WoodAt wood_at(const Wood *w, int s, float cell, V in_re_at[WV], V in_im_at[WV]) {
    int i = (int)cell;
    if (i > BOARD - 2) i = BOARD - 2;
    float b = cell - i, a = 1 - b;
    V y = {0}, speed = {0}, give = {0};
    for (int n = 0; n < WV; n++) {
        V re = a * w->board_out_re[s][i][n] + b * w->board_out_re[s][i + 1][n];
        V im = a * w->board_out_im[s][i][n] + b * w->board_out_im[s][i + 1][n];
        V in_re = a * w->board_in_re[s][i][n] + b * w->board_in_re[s][i + 1][n];
        V in_im = a * w->board_in_im[s][i][n] + b * w->board_in_im[s][i + 1][n];
        V v_re = re * w->rate_re[n] - im * w->rate_im[n], v_im = re * w->rate_im[n] + im * w->rate_re[n];
        y += re * w->re[n] - im * w->im[n];
        speed += v_re * w->re[n] - v_im * w->im[n];
        give += v_re * in_re - v_im * in_im;
        in_re_at[n] = in_re; in_im_at[n] = in_im;
    }
    return (WoodAt){sum(y), sum(speed), sum(give)};
}

static void wood_drift(WoodAt *at, float dt) { at->y += at->speed * dt; }
static void wood_push(WoodAt *at, float force, float dt) { at->speed -= at->give * dt * force; at->y -= at->give * dt * dt * force; }

/* ---- hands ----------------------------------------------------------------------------- */

typedef struct { const float *x, *press, *stiffness, *damping, *rub, *edge; } LeftHand; /* one string, one row per HOLD samples */

static void prepare_nail(const String *s, const Pluck *pl, NailState *n) {
    V give = {0};
    for (int i = 0; i < PV; i++) {
        for (int l = 0; l < LANES; l++) {
            float k = s->k[i][l];
            n->shape[i][l] = sinf(k * pl->nail.x) * expf(-.5f * k * k * pl->nail.width * pl->nail.width);
        }
        give += s->push_q[0][i] * n->shape[i] * n->shape[i];
    }
    n->give = sum(give) * s->scale;
    n->at[0] = pl->path[0];
    n->at[1] = pl->path[1];
}

/* The nail is a small mass on a soft arm. It sticks, slips over the winding and rolls off. */
static void nail_force(const Engine *e, const String *s, const Pluck *pl, NailState *n, float row,
                       float across, float up, float dt, float force[2]) {
    const Nail *N = &pl->nail;
    int i = (int)row;
    const float *a = pl->path + 3 * i;
    float t = row - i, goal[2] = {mix(a[0], a[3], t), mix(a[1], a[4], t)}, lean = mix(a[2], a[5], t);
    for (int d = 0; d < 2; d++) {
        n->speed[d] += dt * (N->arm * (goal[d] - n->at[d]) - N->arm_damping * n->speed[d] - n->load[d]) / N->mass;
        n->at[d] += dt * n->speed[d];
    }
    force[0] = force[1] = n->load[0] = n->load[1] = 0;
    /* distance from the string to the nail, which is a blade 7 mm long */
    float blade[2] = {sinf(lean) * N->side, cosf(lean)}, r[2] = {across - n->at[0], up - n->at[1]};
    float along = clip(r[0] * blade[0] + r[1] * blade[1], 0, .007f);
    float d[2] = {r[0] - along * blade[0], r[1] - along * blade[1]}, dist = sqrtf(d[0] * d[0] + d[1] * d[1]) + 1e-12f;
    float out[2] = {d[0] / dist, d[1] / dist}, side[2] = {-out[1], out[0]};
    float depth = N->tip + s->thickness / 2 - dist + N->rough * roughness(e, n->travelled / 4e-6f);
    if (depth <= 0) return;
    float move[2] = {across - n->last[0], up - n->last[1]}, give = n->give + dt * dt / N->mass;
    float closing = (move[0] * out[0] + move[1] * out[1]) / dt - (n->speed[0] * out[0] + n->speed[1] * out[1]);
    float press = (N->stiffness * depth - N->damping * closing) / (1 + (N->stiffness + N->damping / dt) * give);
    if (press <= 0) return;
    float slip = move[0] * side[0] + move[1] * side[1] - dt * (n->speed[0] * side[0] + n->speed[1] * side[1]);
    float limit = N->friction * press * (.72f + .28f * expf(-fabsf(slip) / dt / .05f));
    float rub = clip(-.9f * slip / give, -limit, limit);
    n->travelled += fabsf(slip + rub * give);
    for (int j = 0; j < 2; j++) force[j] = n->load[j] = press * out[j] + rub * side[j];
}

typedef struct { float pad[2], soft[2], board; } Grip;

/*
 * A fingertip on the string: a spring with loss under the pad, a soft edge 4.5 mm nearer the
 * bridge that only absorbs, and the hard board below. `y` and `soft_move` come in as the string
 * would move without the finger; everything is solved together so that no contact feeds energy in.
 */
static Grip grip(String *s, WoodAt *wood, float gap, float press, float stiffness, float damping, float edge, float bump,
                 const float y[2], const float y_old[2], const float soft_move[2], float dt) {
    Grip g = {{0}, {0}, 0};
    float soft_damping = edge * fminf(1, press / .25f); /* a light touch is only the very tip */
    float absorb = (soft_damping / dt) / (1 + soft_damping * s->soft_give / dt);
    float up = y[0] - absorb * s->cross_give * soft_move[0], across = y[1] - absorb * s->cross_give * soft_move[1];
    float give = s->pad_give - absorb * s->cross_give * s->cross_give;

    float before = wood->y;
    wood_drift(wood, dt);
    float floor = wood->y - gap, floor_old = before - gap, load = -press + stiffness * bump;
    float yield = 1 + give * damping / dt, rest = (up + give * (load + damping * y_old[0] / dt)) / yield;
    if (rest < floor) {
        const float hard = 6e5f, loss = 3.f;
        float push = hard * (floor - rest) + loss * ((floor - floor_old) - (rest - y_old[0])) / dt;
        g.board = push / (1 + (hard + loss / dt) * (give / yield + wood->give * dt * dt));
        if (g.board < 0) g.board = 0;
        rest += give / yield * g.board;
        wood_push(wood, g.board, dt);
    }
    g.pad[0] = load - damping * (rest - y_old[0]) / dt + g.board;

    if (!s->resting) { s->anchor = across; s->resting = 1; }
    float hold = 5 * stiffness, hold_loss = 1.5f * damping, limit = .8f * (press + g.board);
    g.pad[1] = (-hold * (across - s->anchor) - hold_loss * (across - y_old[1]) / dt) / (1 + (hold + hold_loss / dt) * give);
    if (fabsf(g.pad[1]) > limit) {
        g.pad[1] = g.pad[1] > 0 ? limit : -limit;
        s->anchor += (across - s->anchor) * .01f;
    }
    for (int d = 0; d < 2; d++) g.soft[d] = -absorb * (soft_move[d] + s->cross_give * g.pad[d]);
    return g;
}

/* ---- a string that something touches ----------------------------------------------------- */

typedef struct { V *re, *im; float *out; } Shaken; /* where contact forces on the wood go */

static void shake(const Engine *e, Shaken to, const V *in_re, const V *in_im, float cell, float force) {
    for (int n = 0; n < WV; n++) { to.re[n] -= force * in_re[n]; to.im[n] -= force * in_im[n]; }
    if (!to.out) return;
    int i = (int)(cell / 2);
    float b = cell / 2 - i;
    V v = load(to.out) - force * ((1 - b) * e->mix[RIM + i] + b * e->mix[RIM + i + 1]);
    memcpy(to.out, &v, sizeof v);
}

static void handle(const Engine *e, int which, String *s, int sample, float dt, const float ends[4],
                   const LeftHand *hand, const Pluck *plucks, NailState *nails, const int *active, int actives, Shaken to) {
    const float cells = (BOARD - 1) / LENGTH, fine = dt / FINE;
    const int n = vectors(s);
    const V *push_q = s->push_q[0], *push_p = s->push_p[0];
    V *q = s->q[0], *p = s->p[0], *u = s->q[1], *v = s->p[1];
    s->alive = n;
    V end_up = ends[0] + ends[2] * FAR, end_across = ends[1] + ends[3] * FAR;
    float extra = stretched(s) / FINE;

    int row0 = sample / HOLD;
    float place0 = mix(hand->x[row0], hand->x[row0 + 1], (float)(sample % HOLD) / HOLD);
    int pressed = hand->press[row0] > 0 || hand->press[row0 + 1] > 0;
    WoodAt under = {0}, near[NEAR];
    V under_re[WV], under_im[WV];
    float finger_on_wood = 0, near_on_wood[NEAR] = {0};
    if (pressed) under = wood_at(&e->wood, which, place0 * cells, under_re, under_im);
    for (int j = 0; j < s->nears; j++) near[j] = wood_near(&e->wood, which, s->near[j]);

    const V *hit[NEAR];           /* board contacts of the last fine step, still to be applied */
    float hit_force[NEAR];
    int hits = 0;

    for (int step = 0; step < FINE; step++) {
        float row = (sample * FINE + step) % (HOLD * FINE) / (float)(HOLD * FINE);
        float press = mix(hand->press[row0], hand->press[row0 + 1], row), place = 0;
        const V *grid[2][2] = {{0}};
        float w1 = 0;
        int moved = 0;
        if (press > 0) {
            place = mix(hand->x[row0], hand->x[row0 + 1], row);
            if (fabsf(place - s->place) > 1e-6f) {
                moved = 1;
                s->place = place;
                float cell = place / GRID_STEP;
                int i = (int)cell;
                w1 = cell - i;
                grid[0][0] = e->pad_grid[which] + i * PV;  grid[0][1] = grid[0][0] + PV;
                grid[1][0] = e->soft_grid[which] + i * PV; grid[1][1] = grid[1][0] + PV;
            }
        }

        /* 1. apply what the board did, move the ends, turn every partial, read the string under the finger */
        V y0 = {0}, y1 = {0}, o0 = {0}, o1 = {0}, m0 = {0}, m1 = {0}, g_pad = {0}, g_soft = {0}, g_cross = {0};
        for (int i = 0; i < n; i++) {
            V q0 = q[i], p0 = p[i], u0 = u[i], v0 = v[i];
            if (hits) {
                V f = hit_force[0] * hit[0][i];
                for (int j = 1; j < hits; j++) f += hit_force[j] * hit[j][i];
                q0 += push_q[i] * f; p0 += push_p[i] * f;
            }
            if (!step) { p0 -= s->end_kick[i] * end_up; v0 -= s->end_kick[i] * end_across; }
            V c = s->turn_cos[1][0][i], w = s->turn_sin[1][0][i], c_ = s->turn_cos[1][1][i], w_ = s->turn_sin[1][1][i];
            V a = c * q0 - w * p0, b = w * q0 + c * p0, a_ = c_ * u0 - w_ * v0, b_ = w_ * u0 + c_ * v0;
            if (extra != 0) { V g = extra * s->bend[i]; a -= g * b; b += g * a; a_ -= g * b_; b_ += g * a_; }
            q[i] = a; p[i] = b; u[i] = a_; v[i] = b_;
            if (press > 0) {
                if (moved) {
                    V pad = grid[0][0][i] + w1 * (grid[0][1][i] - grid[0][0][i]);
                    V soft = grid[1][0][i] + w1 * (grid[1][1][i] - grid[1][0][i]);
                    s->pad[i] = pad; s->soft[i] = soft;
                    g_pad += push_q[i] * pad * pad; g_soft += push_q[i] * soft * soft; g_cross += push_q[i] * pad * soft;
                }
                V pad = s->pad[i], soft = s->soft[i];
                y0 += pad * a; y1 += pad * a_; o0 += pad * q0; o1 += pad * u0;
                m0 += soft * (a - q0); m1 += soft * (a_ - u0);
            }
        }
        hits = 0;
        if (moved) { s->pad_give = sum(g_pad) * s->scale; s->soft_give = sum(g_soft) * s->scale; s->cross_give = sum(g_cross) * s->scale; }
        float y[2] = {sum(y0), sum(y1)}, y_old[2] = {sum(o0), sum(o1)}, soft_move[2] = {sum(m0), sum(m1)};

        /* 2. the hands */
        float force[MAX_PLUCKS][2];
        for (int j = 0; j < actives; j++) {
            const Pluck *pl = &plucks[active[j]];
            NailState *nail = &nails[active[j]];
            float nail_row = (float)((sample - pl->start) * FINE + step) / (HOLD * FINE), up = 0, across = 0;
            if (!nail->prepared) prepare_nail(s, pl, nail);
            V a = {0}, b = {0};
            for (int i = 0; i < n; i++) { a += nail->shape[i] * q[i]; b += nail->shape[i] * u[i]; }
            up = sum(a); across = sum(b);
            if (!nail->prepared) { nail->last[0] = across; nail->last[1] = up; nail->prepared = 1; }
            nail_force(e, s, pl, nail, nail_row, across, up, fine, force[j]);
            nail->last[0] = across + nail->give * force[j][0]; nail->last[1] = up + nail->give * force[j][1];
            if (press > 0 && (force[j][0] != 0 || force[j][1] != 0)) {
                V on_pad = {0}, on_soft = {0};
                for (int i = 0; i < n; i++) { V r = push_q[i] * nail->shape[i]; on_pad += r * s->pad[i]; on_soft += r * s->soft[i]; }
                float a_ = sum(on_pad) * s->scale, b_ = sum(on_soft) * s->scale;
                y[0] += a_ * force[j][1]; y[1] += a_ * force[j][0]; soft_move[0] += b_ * force[j][1]; soft_move[1] += b_ * force[j][0];
            }
        }
        Grip g = {{0}, {0}, 0};
        if (press > 0) {
            float speed = (hand->x[row0 + 1] - hand->x[row0]) / (HOLD * dt), bump = 0;
            if (fabsf(speed) > 1e-4f)
                bump = hand->rub[row0] * (.55f * sinf(6.2831853f * fmodf(place / s->winding, 1)) + .8f * roughness(e, place / 6e-6f));
            float gap = .0009f + .0135f * powf(1 - place / LENGTH, 1.25f);
            g = grip(s, &under, gap, press, hand->stiffness[row0], hand->damping[row0], hand->edge[row0], bump, y, y_old, soft_move, fine);
            finger_on_wood += g.board / FINE;
        } else s->resting = 0;

        /* 3. the string answers the hands; read it over the board */
        V at_board[NEAR];
        for (int j = 0; j < s->nears; j++) at_board[j] = (V){0};
        for (int i = 0; i < n; i++) {
            V up = {0}, across = {0};
            if (press > 0) {
                up = s->scale * (g.pad[0] * s->pad[i] + g.soft[0] * s->soft[i]);
                across = s->scale * (g.pad[1] * s->pad[i] + g.soft[1] * s->soft[i]);
            }
            for (int j = 0; j < actives; j++) {
                V shape = s->scale * nails[active[j]].shape[i];
                up += force[j][1] * shape; across += force[j][0] * shape;
            }
            if (press > 0 || actives) {
                q[i] += push_q[i] * up; p[i] += push_p[i] * up;
                u[i] += s->push_q[1][i] * across; v[i] += s->push_p[1][i] * across;
            }
            for (int j = 0; j < s->nears; j++) at_board[j] += s->near_shape[s->near[j]][i] * q[i];
        }

        /* 4. the bare string against the board, one place after the other */
        float height[NEAR];
        for (int j = 0; j < s->nears; j++) height[j] = sum(at_board[j]);
        for (int j = 0; j < s->nears; j++) {
            int at = s->near[j];
            wood_drift(&near[j], fine);
            int under_finger = press > 0 && fabsf(e->near_x[at] - place) <= .012f;
            float depth = near[j].y - e->near_gap[at] - height[j];
            if (depth > 0 && !under_finger) {
                /* No loss here: a damper that sees the wood a sample late feeds the string, and a held note hisses for ever. */
                const float hard = 1.2e5f;
                float give = s->near_give[at] + near[j].give * fine * fine;
                float f = hard * depth / (1 + hard * give);
                hit[hits] = s->near_shape[at]; hit_force[hits++] = s->scale * f;
                for (int l = j + 1; l < s->nears; l++) height[l] += s->near_cross[at][s->near[l]] * f;
                wood_push(&near[j], f, fine);
                near_on_wood[j] += f / FINE;
            }
        }
    }

    V slopes[2] = {{0}}, squares = {0};
    for (int i = 0; i < n; i++) {
        if (hits) {
            V f = hit_force[0] * hit[0][i];
            for (int j = 1; j < hits; j++) f += hit_force[j] * hit[j][i];
            q[i] += push_q[i] * f; p[i] += push_p[i] * f;
        }
        V a = s->k[i] * q[i], b = s->k[i] * u[i];
        slopes[0] += a; slopes[1] += b; squares += a * a + b * b;
    }
    for (int d = 0; d < 2; d++) { s->bridge[d] = sum(slopes[d]); s->tail[d] = sum(slopes[d] * FAR); }
    s->slope = sum(squares);

    if (finger_on_wood > 0) shake(e, to, under_re, under_im, place0 * cells, finger_on_wood);
    for (int j = 0; j < s->nears; j++)
        if (near_on_wood[j] > 0) shake(e, to, e->wood.near_in_re[which][s->near[j]], e->wood.near_in_im[which][s->near[j]], e->near_x[s->near[j]] * cells, near_on_wood[j]);
}

/* ---- waves along the string ---------------------------------------------------------------- */

/* A string swung wide is longer, so its tension pulses; those pulses run along it as fast waves. */
static float stretching(String *s) {
    enum { USED = 6 };            /* vectors of partials that matter here */
    float a[2][(USED + 2) * LANES] = {{0}}, back[2][LANES * 2] = {{0}}, total = 0;
    int n = s->alive < USED ? s->alive : USED;
    for (int d = 0; d < 2; d++) {
        for (int i = 0; i < n; i++) { V v = s->k[i] * s->q[d][i]; memcpy(a[d] + i * LANES, &v, sizeof v); }
        for (int j = 0; j < STRETCH - 1; j++) back[d][j] = a[d][STRETCH - 2 - j];
    }
    for (int j = 1; j <= STRETCH; j++) {
        V v = {0};
        for (int d = 0; d < 2; d++)
            for (int i = 0; i < n * LANES; i += LANES) v += load(a[d] + i) * load(a[d] + i + j);
        float drive = 2 * sum(v);
        for (int d = 0; d < 2; d++)
            for (int i = 0; i < j - 1; i++) drive += a[d][i] * back[d][i + STRETCH - j];
        const float *r = s->stretch[j - 1];
        float *w = s->wave[j - 1], now = r[0] * w[0] - r[1] * w[1] + r[2] * drive;
        w[1] = w[0]; w[0] = now;
        total += r[3] * now;
    }
    return total;
}

/* Pictures of the moving parts, for tools/film.py. Nobody else needs them. */
typedef struct {
    int first, every, frames;     /* in samples */
    float *strings;               /* frames x STRINGS x (up, across) x partials */
    float *wood;                  /* frames x (real, imaginary) x modes */
    float *nails;                 /* frames x (across, up), of the pluck that comes first */
} Film;

static void expose(const Film *f, int t, const Engine *e, const NailState *nails) {
    int i = (t - f->first) / f->every;
    if (t < f->first || (t - f->first) % f->every || i >= f->frames) return;
    for (int s = 0; s < STRINGS; s++) memcpy(f->strings + (size_t)(i * STRINGS + s) * 2 * PV * LANES, e->string[s].q, sizeof e->string[s].q);
    memcpy(f->wood + (size_t)i * 2 * WV * LANES, e->wood.re, sizeof e->wood.re);
    memcpy(f->wood + (size_t)(i * 2 + 1) * WV * LANES, e->wood.im, sizeof e->wood.im);
    memcpy(f->nails + 2 * i, nails[0].at, sizeof nails[0].at);
}

/* ---- the loop -------------------------------------------------------------------------------- */

/*
 * hands: 6 tables (place, press, stiffness, damping, rub, edge), each STRINGS x rows, one row per HOLD samples.
 * plucks: sorted by start. out: (samples - skip) x CHANNELS. film: NULL, or where to put pictures. Returns string-samples that needed fine steps.
 */
int engine_run(const Engine *instrument, float rate, int samples, int skip, const float *hands, int rows,
               const Pluck *plucks, int count, float *out, const Film *film) {
    Engine *e = aligned_alloc(64, (sizeof(Engine) + 63) / 64 * 64);
    NailState *nails = aligned_alloc(64, sizeof(NailState) * (count + 1));
    if (!e || !nails) { free(e); free(nails); return -1; }
    memcpy(e, instrument, sizeof *e);
    memset(nails, 0, sizeof(NailState) * (count + 1));
    Wood *wood = &e->wood;
    const float dt = 1 / rate;
    float end[RIM] = {0}, force[RIM] = {0};
    V shaken_re[WV] = {{0}}, shaken_im[WV] = {{0}};
    int first = 0, busy = 0;

    for (int t = 0; t < samples; t++) {
        float *frame = t >= skip ? out + (size_t)(t - skip) * CHANNELS : NULL;
        while (first < count && t >= plucks[first].start + (plucks[first].rows - 1) * HOLD) first++;

        for (int i = 0; i < STRINGS; i++) {
            String *s = &e->string[i];
            int active[MAX_PLUCKS], actives = 0;
            for (int j = first; j < count && plucks[j].start <= t && actives < MAX_PLUCKS; j++)
                if (plucks[j].string == i && t < plucks[j].start + (plucks[j].rows - 1) * HOLD) active[actives++] = j;
            if ((t + 2 * i) % LOOK == 0) look_at_board(e, s, rate);
            LeftHand hand = {hands + i * rows, hands + (STRINGS + i) * rows, hands + (2 * STRINGS + i) * rows,
                             hands + (3 * STRINGS + i) * rows, hands + (4 * STRINGS + i) * rows,
                             hands + (5 * STRINGS + i) * rows};
            int row = t / HOLD;
            const float ends[4] = {end[3 * i], end[3 * i + 1], end[21 + 2 * i], end[22 + 2 * i]};
            if (actives || s->nears || hand.press[row] > 0 || hand.press[row + 1] > 0) {
                busy++;
                handle(e, i, s, t, dt, ends, &hand, plucks, nails, active, actives, (Shaken){shaken_re, shaken_im, frame});
            } else {
                s->resting = 0;
                float extra = stretched(s), slope = 0;
                int measure = s->slope > NEGLIGIBLE_STRETCH / 2 || ((t + i) & 31) == 0;
                ring(s, 0, ends[0], ends[2], extra, measure ? &slope : NULL);
                ring(s, 1, ends[1], ends[3], extra, measure ? &slope : NULL);
                if (measure) s->slope = slope;
                if (((t + i) & 63) == 0) prune(s);
            }
        }

        for (int n = 0; n < WV; n++) {
            V a = wood->re[n] + dt * shaken_re[n], b = wood->im[n] + dt * shaken_im[n];
            wood->re[n] = wood->turn_cos[n] * a - wood->turn_sin[n] * b;
            wood->im[n] = wood->turn_sin[n] * a + wood->turn_cos[n] * b;
            shaken_re[n] = shaken_im[n] = (V){0};
        }
        V ends_now[3] = {{0}};
        for (int j = 0; j < wood->shapes; j++) {
            V y = {0};
            for (int n = 0; n < WV; n++) y += wood->out_re[j][n] * wood->re[n] - wood->out_im[j][n] * wood->im[n];
            float move = sum(y);
            for (int i = 0; i < 3; i++) ends_now[i] += move * load(wood->rim_of[j] + i * LANES);
        }
        memcpy(end, ends_now, sizeof end);

        for (int i = 0; i < STRINGS; i++) {
            String *s = &e->string[i];
            int ringing = s->alive * LANES < s->partials ? s->alive * LANES : s->partials;
            float extra = stretched(s), tension = s->tension + extra;
            float every = 2 / LENGTH * ringing;
            for (int d = 0; d < 2; d++) {
                float a = end[3 * i + d], b = end[21 + 2 * i + d];
                force[3 * i + d] = tension * (s->bridge[d] - every * a + (b - a) / LENGTH);
                force[21 + 2 * i + d] = tension * (s->tail[d] - every * b - (b - a) / LENGTH);
            }
            force[3 * i + 2] = extra;
            if (s->slope > LOUD_STRETCH) s->wave_left = (int)(rate / 20);
            if (s->wave_left > 0) { s->wave_left--; force[3 * i + 2] += stretching(s); }
        }

        V common = {0};
        for (int i = 0; i < RIM; i++) common += force[i] * dt * wood->rim[i];
        for (int n = 0; n < WV; n++)
            for (int j = 0; j < wood->shapes; j++) { wood->re[n] += common[j] * wood->in_re[j][n]; wood->im[n] += common[j] * wood->in_im[j][n]; }
        if (frame) {
            V v = load(frame);
            for (int i = 0; i < RIM; i++) v += force[i] * e->mix[i];
            memcpy(frame, &v, sizeof v);
        }
        if (film) expose(film, t, e, nails);
    }
    free(e); free(nails);
    return busy;
}
