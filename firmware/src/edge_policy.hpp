#pragma once
#include <stdint.h>

namespace edge {
enum class Plan { Reject, Review, Compare, Investigate };
enum class Gate { Hold, Repeat, Busy, Preview };
struct Policy {
    uint32_t job=0, started=0, result=0, received=0, decisionCount=0;
    uint32_t seen=0, lastPush=0;
    bool running=false, pushed=false, valid=false, aligned=false;
    int gap=0, change=0;
    Plan plan=Plan::Reject;
    bool expired(uint32_t now) {
        if (running && now-started>=35000) running=false;
        if (valid && now-received>=600000) valid=false;
        return !running;
    }
    uint32_t begin(uint32_t now) {
        if (!expired(now)) return 0;
        if (++job==0) ++job;
        running=true; started=now;
        return job;
    }
    void cancel(){ running=false; }
    // state: 1 = fresh, 2 = outside regular hours. bp are relative to each prior close.
    Plan observe(uint32_t id, uint32_t now, unsigned state, unsigned age,
                 int move, bool comparable, int benchmark) {
        if (expired(now) || id!=job) return Plan::Reject;
        running=false; ++decisionCount;
        if ((state!=1 && state!=2) || (state==1 && age>120) ||
            age>604800 || move < -10000 || move>100000 || benchmark < -10000 || benchmark>100000)
            return Plan::Reject;
        change=move; aligned=comparable;
        gap=aligned ? change-benchmark : 0;
        result=id; received=now; valid=true;
        if (state==2) return plan=Plan::Review;
        if (gap>=50 || gap<=-50 || move>=150 || move<=-150) return plan=Plan::Investigate;
        return plan=Plan::Compare;
    }
    bool recall(uint32_t now) { expired(now); return valid; }
    Gate gate(uint32_t id,uint32_t now,unsigned age,unsigned priority,bool confirmed,bool quiet,bool busy) {
        if (!id || !confirmed || age>120 || priority<70 || priority>100) return Gate::Hold;
        if (id==seen) return Gate::Repeat;
        seen=id;
        if (quiet || busy || running) return Gate::Busy;
        if (pushed && now-lastPush<900000) return Gate::Hold;
        lastPush=now; pushed=true;
        return Gate::Preview;
    }
};
}
