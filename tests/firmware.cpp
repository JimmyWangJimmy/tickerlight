#include <initializer_list>
#include "../firmware/src/signal.h"
#include <cassert>
int main(){
    Signal s;
    assert(s.parse("TL1 S 21 42 16 3 3600 1"));
    assert(s.r==42 && s.seq==21 && s.level(1800)>.99f);
    for(auto msg: {"TL1 S 3 200 0 0 1200 1","TL1 S 1 0 0 0 1 2","TL1 S -1 1 2 3 5000 1",
                  "TL1 S 1 2 3 4 5000 3","TL1 S 1 2 3 4 5000 2 extra","TL1 S 9999999 3 4 5 6000 0"})
        assert(!s.parse(msg));
    assert(s.seq==21);
    assert(expired(6000,0) && !expired(5999,0) && !expired(100,UINT32_MAX-10));
    Button key;
    assert(key.update(true,2)==Gesture::None);
    key.update(false,12); key.update(true,15);key.update(true,45);key.update(false,100);
    assert(key.update(false,130)==Gesture::Explain && key.count==1);
    key.update(true,150);key.update(true,180);key.update(false,1050);
    assert(key.update(false,1080)==Gesture::Quiet && key.count==2);
}
