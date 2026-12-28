#pragma once
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

struct Signal {
    int seq = 0, r = 0, g = 0, b = 0, period = 4000, mode = 0;
    bool parse(const char* line) {
        Signal next;
        char extra;
        if (strlen(line) > 48 || strspn(line, "TL1S 0123456789") != strlen(line)) return false;
        // Limit every conversion before applying bounds.
        if (sscanf(line, "TL1 S %6d %3d %3d %3d %4d %1d%c", &next.seq, &next.r,
                   &next.g, &next.b, &next.period, &next.mode, &extra) != 6) return false;
        char canonical[64];
        snprintf(canonical, sizeof canonical, "TL1 S %d %d %d %d %d %d",
                 next.seq, next.r, next.g, next.b, next.period, next.mode);
        if (strcmp(canonical, line) || next.r > 64 || next.g > 64 || next.b > 64 ||
            next.period < 1200 || next.period > 8000 || next.mode > 2) return false;
        *this = next;
        return true;
    }
    float level(uint32_t t) const {
        if (!mode) return 0;
        float v = 0.5f - 0.5f * cosf(6.2831853f * (t % period) / period);
        return mode == 2 ? 0.20f + 0.80f * v : 0.08f + 0.92f * v * v;
    }
};

enum class Gesture { None, Explain, Quiet };

struct Button {
    bool raw = false, down = false;
    uint32_t changed = 0, start = 0, count = 0;
    Gesture update(bool input, uint32_t now) {
        if (input != raw) {
            raw = input;
            changed = now;
        }
        if (raw == down || now - changed < 30) return Gesture::None;
        down = raw;
        if (down) {
            start = now;
            return Gesture::None;
        }
        ++count;
        return now - start >= 900 ? Gesture::Quiet : Gesture::Explain;
    }
};

inline bool expired(uint32_t now, uint32_t last) { return now - last >= 6000; }
