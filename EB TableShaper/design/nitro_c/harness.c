// Runs the translated units the way the device wires them: scan.nitro -> wavetable LFO (as ref.py's Lfo) ->
// tableshaper.nitro -> mix.nitro (an empty FX slot). From EB WaveFilter's harness.c.
#include <math.h>
extern float S_sr, S_position, S_spread, S_phase, S_index, S_sync[2];
extern void S_process(void);
extern float T_sr, T_in[2], T_position, T_drive, T_bias, T_spread, T_tone, T_table, T_sync[2];
extern int T_autogain, T_quality;
extern float T_out[2], T_display[4], T_display2[4];
extern void T_process(void);
extern void T_reset(void);
extern float M_sr, M_wet[2], M_dry[2], M_mix, M_output, M_out[2];
extern int M_quality;
extern void M_process(void);
extern void M_reset(void);

// the scope tiles (tile<n>.nitro), fed the shaper's display as the device wires them
#define TILE(t) extern float X##t##_sr, X##t##_scope[4], X##t##_head[4], X##t##_d0[4], X##t##_d1[4], X##t##_d2[4]; \
    extern void X##t##_process(void); extern void X##t##_reset(void);
TILE(0) TILE(1) TILE(2) TILE(3) TILE(4) TILE(5) TILE(6) TILE(7)
static float scope_out[96];
#define RUNTILE(t) for (int k = 0; k < 4; k++) { X##t##_scope[k] = T_display[k]; X##t##_head[k] = T_display2[k]; } X##t##_process(); \
    for (int k = 0; k < 4; k++) { scope_out[12 * t + k] = X##t##_d0[k]; scope_out[12 * t + 4 + k] = X##t##_d1[k]; \
                                  scope_out[12 * t + 8 + k] = X##t##_d2[k]; }

// the tiles' twelve floats each after the last run (8 x 12)
void scope(float *out) { for (int k = 0; k < 96; k++) out[k] = scope_out[k]; }

static float prev = 0.0f;
static unsigned jit = 1u, jlate = 0u;
#define NP 9

// params: n x NP (position, drive, bias, spread, tone, mix, output, autogain, quality); frames: nframes x 2048, used
// before sample `swap`, frames2 (nframes2 x 2048) from then on
void run(int n, const float *xl, const float *xr, const float *params, const float *frames, int nframes,
         const float *frames2, int nframes2, int swap, int lat, float sr, float *outl, float *outr, float *wetl,
         float *wetr, int warm, int fresh)
{
    S_sr = sr;
    T_sr = sr;
    M_sr = sr;
    if (fresh) { T_reset(); M_reset(); X0_reset(); X1_reset(); X2_reset(); X3_reset(); X4_reset(); X5_reset(); X6_reset(); X7_reset(); prev = 0.0f; }
    X0_sr = X1_sr = X2_sr = X3_sr = X4_sr = X5_sr = X6_sr = X7_sr = sr;
    for (int i = -warm; i < n; i++) {
        const float *p = params + NP * (i < 0 ? 0 : i);
        const float *fr = i >= swap ? frames2 : frames;
        int nf = i >= swap ? nframes2 : nframes;
        S_position = p[0];
        S_spread = p[3];
        S_process();
        float f = S_index * (nf - 1);
        int i0 = (int)floorf(f);
        int i1 = i0 + 1 < nf ? i0 + 1 : nf - 1;
        float a = f - i0;
        int j = ((int)lrintf(S_phase * 2048.0f)) % 2048;
        float now = (1 - a) * fr[i0 * 2048 + j] + a * fr[i1 * 2048 + j];
        float t = now;
        // lat 1: the LFO a sample late; lat 2: late or not, at random from window to window (Bitwig's may vary)
        if (lat == 2 && S_sync[1] < 0.5f) { jit = (jit * 1103515245u + 12345u); jlate = (jit >> 16) & 1u; }
        if (lat == 1 || (lat == 2 && jlate)) { t = prev; }
        prev = now;
        T_table = t;
        T_sync[0] = S_sync[0];
        T_sync[1] = S_sync[1];
        T_position = p[0]; T_drive = p[1]; T_bias = p[2]; T_spread = p[3]; T_tone = p[4];
        M_mix = p[5]; M_output = p[6]; T_autogain = p[7] > 0.5f; T_quality = (int)p[8]; M_quality = (int)p[8];
        T_in[0] = i < 0 ? 0.0f : xl[i];
        T_in[1] = i < 0 ? 0.0f : xr[i];
        T_process();
        RUNTILE(0) RUNTILE(1) RUNTILE(2) RUNTILE(3) RUNTILE(4) RUNTILE(5) RUNTILE(6) RUNTILE(7)
        M_wet[0] = T_out[0]; M_wet[1] = T_out[1];
        M_dry[0] = T_in[0]; M_dry[1] = T_in[1];
        M_process();
        if (i >= 0) {
            outl[i] = M_out[0];
            outr[i] = M_out[1];
            wetl[i] = T_out[0];
            wetr[i] = T_out[1];
        }
    }
}
