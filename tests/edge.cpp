#include "../firmware/src/edge_policy.hpp"
#include "../firmware/src/editor.hpp"
#include <cstring>
#include <cassert>
#include <cstdio>

int main(){
    using namespace edge;
    editor::Entry entry;
    entry.start(5);
    for (char k: "qqx") if(k) assert(entry.update(k,6)==editor::Action::Changed);
    entry.update('\b',7);
    entry.update('Q',8);
    assert(entry.update('\r',9)==editor::Action::Submit && !std::strcmp(entry.code,"QQQ"));
    entry.start(10);
    assert(entry.update('1',45010)==editor::Action::Cancel);
    entry.start(45011);
    assert(entry.update('/',45012)==editor::Action::Cancel);
    Policy p;
    auto job=p.begin(1);
    assert(job && !p.begin(2));
    assert(p.observe(job+1,100,1,1,100,true,101)==Plan::Reject && p.running);
    assert(p.observe(job,101,2,30,53,true,79)==Plan::Review && p.gap==-26);
    assert(p.recall(150));
    assert(!p.recall(600101));
    job=p.begin(610000);
    assert(p.observe(job,610001,1,121,50,false,0)==Plan::Reject);
    job=p.begin(610002);
    assert(p.observe(job,610004,1,10,50,false,0)==Plan::Compare && !p.aligned);
    job=p.begin(610005);
    assert(p.observe(job,610008,1,20,-45,true,10)==Plan::Investigate);
    job=p.begin(610010);p.cancel();
    assert(p.observe(job,610020,2,10,0,true,0)==Plan::Reject);
    job=p.begin(620000);
    assert(p.observe(job,660000,1,10,0,true,0)==Plan::Reject);
    assert(p.gate(11,670000,1,95,false,false,false)==Gate::Hold);
    assert(p.gate(12,671000,1,95,true,true,false)==Gate::Busy);
    assert(p.gate(13,672000,1,95,true,false,true)==Gate::Busy);
    assert(p.gate(14,673000,1,95,true,false,false)==Gate::Preview);
    assert(p.gate(14,674000,1,95,true,false,false)==Gate::Repeat);
    assert(p.gate(15,675000,1,95,true,false,false)==Gate::Hold);
    assert(p.gate(16,1675000,1,95,true,false,false)==Gate::Preview);
    assert(p.gate(17,1675100,200,95,true,false,false)==Gate::Hold);
    job=p.begin(UINT32_MAX-5);
    assert(p.observe(job,8,2,30,-90,true,-20)==Plan::Review);
    printf("Cardputer policy OK (%zu bytes)\n",sizeof(p));
}
