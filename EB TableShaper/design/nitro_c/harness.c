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

static float prev = 0.0f;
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
    if (fresh) { T_reset(); prev = 0.0f; }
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
        if (lat) { t = prev; prev = now; }
        T_table = t;
        T_sync[0] = S_sync[0];
        T_sync[1] = S_sync[1];
        T_position = p[0]; T_drive = p[1]; T_bias = p[2]; T_spread = p[3]; T_tone = p[4];
        M_mix = p[5]; M_output = p[6]; T_autogain = p[7] > 0.5f; T_quality = (int)p[8]; M_quality = (int)p[8];
        T_in[0] = i < 0 ? 0.0f : xl[i];
        T_in[1] = i < 0 ? 0.0f : xr[i];
        T_process();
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
