// Runs the translated units the way the device wires them: scan.nitro -> wavetable LFO (as ref.py's Lfo) -> filter
// -> mix.nitro (an empty FX slot). freq is 0..1 here, as before rev 8: the filter gets 20 Hz * 1000^freq.
#include <math.h>
extern float S_sr, S_position, S_phase, S_index, S_sync[2];
extern void S_process(void);
extern float W_sr, W_in[2], W_position, W_freq, W_depth, W_res, W_table, W_sync[2];
extern float M_sr, M_wet[2], M_dry[2], M_mix, M_output, M_out[2];
extern void M_process(void);
extern int W_invert, W_autogain, W_phase;
extern float W_out[2], W_display[4], W_display2[4];
extern void W_process(void);
extern void W_reset(void);

static float prev = 0.0f;

// params: n x 9 (position, freq, depth, res, mix, output, invert, autogain, phase); frames: nframes x 2048
void run(int n, const float *xl, const float *xr, const float *params, const float *frames, int nframes, int lat,
         float sr, float *outl, float *outr, float *disp, int warm, int fresh)
{
    S_sr = sr;
    W_sr = sr;
    M_sr = sr;
    if (fresh) { W_reset(); prev = 0.0f; }
    for (int i = -warm; i < n; i++) {
        const float *p = params + 9 * (i < 0 ? 0 : i);
        S_position = p[0];
        S_process();
        float f = S_index * (nframes - 1);
        int i0 = (int)floorf(f);
        int i1 = i0 + 1 < nframes ? i0 + 1 : nframes - 1;
        float a = f - i0;
        float ph = S_phase * 2048.0f;
        int j0 = ((int)floorf(ph)) % 2048;
        int j1 = (j0 + 1) % 2048;
        float b = ph - floorf(ph);
        float v0 = (1 - b) * frames[i0 * 2048 + j0] + b * frames[i0 * 2048 + j1];
        float v1 = (1 - b) * frames[i1 * 2048 + j0] + b * frames[i1 * 2048 + j1];
        float now = (1 - a) * v0 + a * v1;
        float t = now;
        if (lat) { t = prev; prev = now; }
        W_table = t;
        W_sync[0] = S_sync[0];
        W_sync[1] = S_sync[1];
        W_position = p[0]; W_freq = 2.9957323f + p[1] * 6.9077553f; W_depth = p[2]; W_res = p[3]; M_mix = p[4]; M_output = p[5];
        W_invert = p[6] > 0.5f; W_autogain = p[7] > 0.5f; W_phase = p[8] > 0.5f ? 1 : 0;
        W_in[0] = i < 0 ? 0.0f : xl[i];
        W_in[1] = i < 0 ? 0.0f : xr[i];
        W_process();
        M_wet[0] = W_out[0]; M_wet[1] = W_out[1];
        M_dry[0] = W_in[0]; M_dry[1] = W_in[1];
        M_process();
        if (i >= 0) {
            outl[i] = M_out[0];
            outr[i] = M_out[1];
            if (disp) {
                for (int k = 0; k < 4; k++) { disp[8 * i + k] = W_display[k]; disp[8 * i + 4 + k] = W_display2[k]; }
            }
        }
    }
}
