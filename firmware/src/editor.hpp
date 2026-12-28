#pragma once
#include <stdint.h>
namespace editor {
enum class Action { Ignored, Changed, Submit, Cancel };
struct Entry {
    char code[13] = {};
    unsigned length=0;
    bool active=false;
    uint32_t at=0;
    void start(uint32_t now){active=true; code[0]=0; length=0; at=now;}
    Action update(char key,uint32_t now) {
        if (!active) return Action::Ignored;
        if (key=='/' || key==27 || now-at>=45000) {
            active=false;
            return Action::Cancel;
        }
        at=now;
        if (key=='\r') {
            active=false;
            return length?Action::Submit:Action::Cancel;
        }
        if (key=='\b') {
            if (length) code[--length]=0;
            return Action::Changed;
        }
        if (key>='a' && key<='z') key-='a'-'A';
        if (((key>='0'&&key<='9')||(key>='A'&&key<='Z')||key=='.') && length<12) {
            code[length++]=key; code[length]=0;
            return Action::Changed;
        }
        return Action::Ignored;
    }
};
}
