#pragma once
// Cardputer-Adv only. Mic and speaker never own the codec at the same time.
#include <M5Cardputer.h>
#include "radio.hpp"
#include "edge_policy.hpp"
#include "editor.hpp"
#include <mbedtls/base64.h>

namespace adv {
constexpr int block = 640;  // 40 ms, 16 kHz mono
static int16_t pcm[3][block];
// 24 kHz, signed little-endian. The two slots handed to M5 remain owned by
// the mixer until released. Keep three slots in reserve, including the writer.
constexpr unsigned samples = 960, depth = 12;
static int16_t fifo[depth][samples];
static uint16_t lengths[depth];
static unsigned head, queued;
static bool buffered, draining, dry;
static uint32_t underruns, sentSamples, began, elapsed, tailAt, peak;
static uint32_t captureBlocks, capturePeak;

static uint8_t compressed[block], ascii[864];
static M5Canvas canvas(&M5.Display);
static bool hw, codec, matrix, screen, pressed, consumed, mic, speaker, enabled, finishing;
static uint32_t change, start, lastAudio, lastDraw, lastKey, turn, panels, played, packets;
static unsigned slot, pending;
static char panel[200] = "CONNECT -- -- -- -- USB -", status[26] = "CONNECTING";
static bool dirty = true;
static uint32_t statusAt;
static bool raw, armed;
static int volume=68;
// Double buffer: only swap after the entire 240x135 RGB332 image validates.
constexpr size_t chunkBytes=1800, frameSize=240*135;
static uint8_t *front, *back;
static uint32_t frameId, incoming, shown;
static unsigned nextPart;
void bitmap(char *s) {
    unsigned id, part;
    int offset=0;
    if (!front || !back || sscanf(s,"TL2 F %u %u %n",&id,&part,&offset)!=2 ||
        !offset || !id || part>=frameSize/chunkBytes) { radio::link.println("TL2 IMG ERR"); return; }
    if (!part) { incoming=id; nextPart=0; }
    size_t len=0;
    if (incoming!=id || part!=nextPart ||
        mbedtls_base64_decode(back+part*chunkBytes,chunkBytes,&len,
            (const unsigned char*)s+offset,strlen(s+offset)) || len!=chunkBytes) {
        radio::link.println("TL2 IMG ERR"); return;
    }
    if (++nextPart==frameSize/chunkBytes) {
        uint32_t a=1,b=0;
        for (size_t i=0;i<frameSize;++i) { a=(a+back[i])%65521; b=(b+a)%65521; }
        if (((b<<16)|a)!=id) { radio::link.println("TL2 IMG ERR"); return; }
        auto tmp=front; front=back; back=tmp;
        frameId=id; dirty=true;
    }
    radio::link.printf("TL2 IMG %u %u\n",id,part);
}
static uint32_t lastRelease;

uint8_t encode(int v) {
    unsigned sign = v < 0 ? 128 : 0;
    if (v < 0) v = -v;
    if (v > 32635) v = 32635;
    v += 132;
    int e = 7;
    for (int mask = 16384; e && !(v & mask); mask >>= 1) --e;
    return ~(sign | e << 4 | ((v >> (e + 3)) & 15));
}
int16_t decode(uint8_t u) {
    u = ~u;
    int x = (((u & 15) << 3) + 132) << ((u >> 4) & 7);
    return u & 128 ? 132 - x : x - 132;
}
void label(const char* text) {
    snprintf(status, sizeof(status), "%s", text);
    dirty = true; statusAt = millis();
}
static edge::Policy agent;
static editor::Entry entry;
static void edit(char key, uint32_t now) {
    switch (entry.update(key,now)) {
        case editor::Action::Cancel: radio::link.println("TL2 PAGE x"); break;
        case editor::Action::Submit: radio::link.printf("TL2 FIND %s\n",entry.code); break;
        case editor::Action::Changed: radio::link.printf("TL2 EDIT %s\n",entry.length?entry.code:"_"); break;
        default: break;
    }
}
static char savedTime[20], savedSource[10];
static uint32_t savedPrice, recallAt, recalls;
static bool recalling, localQuiet, localBusy;
static bool recall(uint32_t now) {
    if (mic || speaker || !agent.recall(now)) return false;
    recalling=dirty=true; recallAt=now; ++recalls;
    return true;
}
static uint32_t research() {
    if (speaker || mic) return 0;
    uint32_t id=agent.begin(millis());
    if (id) { recalling=false; dirty=true; }
    return id;
}
static void agentCommand(const char* s) {
    uint32_t now=millis();
    unsigned id,state,age,price,aligned,rank;
    int move,benchmark;
    char tm[20],src[10],extra;
    if (strlen(s)>110) { radio::link.println("TL2 DEC INVALID"); return; }
    if (!strcmp(s,"RUN")) {
        radio::link.printf("TL2 DEC QUOTE %u\n",(unsigned)research()); return;
    }
    if (!strcmp(s,"RECALL")) {
        radio::link.printf("TL2 DEC CACHE %u\n",recall(now)?(unsigned)agent.result:0); return;
    }
    if (!strcmp(s,"BACK")) { recalling=false; dirty=true; radio::link.println("TL2 DEC BACK"); return; }
    if (sscanf(s,"FAIL %10u %c",&id,&extra)==1) {
        if(id==agent.job) { agent.cancel();dirty=true; }
        radio::link.println("TL2 DEC END");return;
    }
    if (sscanf(s,"OBS %10u %1u %9u %9u %7d %1u %7d %19s %9s %c",&id,&state,&age,&price,&move,&aligned,&benchmark,tm,src,&extra)==9 && price>0 && aligned<=1) {
        auto plan=agent.observe(id,now,state,age,move,aligned,benchmark);
        dirty=true;
        if (plan!=edge::Plan::Reject) {
            savedPrice=price;
            strcpy(savedTime,tm); strcpy(savedSource,src);
        }
        const char* name=plan==edge::Plan::Review?"REVIEW":plan==edge::Plan::Investigate?"INVESTIGATE":plan==edge::Plan::Compare?"COMPARE":"REJECT";
        radio::link.printf("TL2 DEC %s %u %d\n",name,id,agent.gap); return;
    }
    if (sscanf(s,"GATE %10u %9u %3u %1u %c",&id,&age,&rank,&state,&extra)==4) {
        auto gate=agent.gate(id,now,age,rank,state==1,localQuiet,localBusy||mic||speaker||pressed||recalling);
        const char* name=gate==edge::Gate::Preview?"PREVIEW":gate==edge::Gate::Repeat?"REPEAT":gate==edge::Gate::Busy?"BUSY":"HOLD";
        radio::link.printf("TL2 DEC %s %u\n",name,id);return;
    }
    radio::link.println("TL2 DEC INVALID");
}
static void drawRecall(bool connected) {
    auto& d=canvas;
    d.fillSprite(0x0863); d.setTextFont(1); d.setTextColor(0xffff,0x0863);
    d.setTextSize(2); d.drawString("QQQ",7,6);
    d.setTextSize(1); d.setTextColor(0xfd86,0x0863);
    d.drawRightString(connected?"CACHED / NOT LIVE":"OFFLINE / CACHED",233,10);
    d.setTextSize(3); d.setTextColor(0xffff,0x0863);
    char line[42];
    snprintf(line,sizeof(line),"%u.%02u",(unsigned)savedPrice/100,(unsigned)savedPrice%100);
    d.drawString(line,6,31);
    d.setTextSize(2);
    snprintf(line,sizeof(line),"%+.2f%%",agent.change/100.0);
    d.drawRightString(line,234,37);
    d.drawFastHLine(7,67,226,0x2945);
    if (agent.aligned) snprintf(line,sizeof(line),"vs SPY  %+.2f pp",agent.gap/100.0);
    else strcpy(line,"SPY unavailable");
    d.drawString(line,6,74);
    d.setTextSize(1); d.setTextColor(0x9dfb,0x0863);
    snprintf(line,sizeof(line),"%s  %s ET",savedSource,savedTime);
    d.drawString(line,7,100);
    d.drawString("B  RESEARCH    X  RETURN",7,119);
    d.pushSprite(0,0); ++panels; shown=0;
}
void init() {
    auto cfg = M5.config();
    cfg.serial_baudrate = 0;
    cfg.internal_imu = false;
    cfg.internal_rtc = false;
    cfg.led_brightness = 0;
    M5Cardputer.begin(cfg, true);
    hw = M5.getBoard() == m5::board_t::board_M5CardputerADV;
    if (M5.Display.width() < M5.Display.height()) {
        M5.Display.setRotation((M5.Display.getRotation()+1)&3);
    }
    canvas.setColorDepth(8);
    M5.Display.setBrightness(255); // GPIO38 is shared with RGB power.
    screen = M5.Display.width() == 240 && M5.Display.height() == 135 &&
             canvas.createSprite(240, 135);
    if (screen) {
        front=(uint8_t*)malloc(frameSize); back=(uint8_t*)malloc(frameSize);
    }
    codec = hw && M5.In_I2C.scanID((uint8_t)0x18);
    matrix = hw && M5.In_I2C.scanID((uint8_t)0x34);
    M5.Speaker.setVolume(volume);
    label(hw && codec ? "USB WAIT" : "CHECK CODEC");
}
void draw(uint32_t now, bool connected, bool alert) {
    if (!screen || !dirty || now - lastDraw < 90) return;
    lastDraw = now; dirty = false;
    if (recalling && !mic && !speaker && !alert) { drawRecall(connected);return; }
    if (connected && frameId) {
        memcpy(canvas.getBuffer(), front, frameSize);
        if (mic || speaker || alert || agent.running || (strcmp(status,"HOLD G0 TO TALK") && strcmp(status,"VOICE OFF"))) {
            int bg = mic ? 0x0612 : speaker ? 0x237f : alert ? 0xfc65 : 0x29ca;
            canvas.fillRect(0,114,240,21,bg);
            canvas.setTextFont(1); canvas.setTextSize(1); canvas.setTextColor(0xffff,bg);
            canvas.drawCenterString(alert && !mic && !speaker ? "ALERT   /   ENTER ACK" :
              agent.running && !mic && !speaker ? "QQQ RESEARCH   /   X CANCEL" : status,120,120);
        }
        canvas.pushSprite(0,0);
        ++panels; shown=frameId;
        return;
    }
    if (!connected) frameId=shown=0;
    char code[14], price[17], pct[14], tm[16], src[12], state[12], points[81];
    if (sscanf(panel,"%13s %16s %13s %15s %11s %11s %80s",code,price,pct,tm,src,state,points)!=7) return;
    ++panels;
    auto& d = canvas;
    const int ink=0xe73e, muted=0x8495, bg=0x0863;
    const int hue = !strcmp(state,"DEMO") ? 0xc5ff : (strcmp(state,"FRESH") && strcmp(state,"DELAY")) ? 0x95bf : (*pct=='-'?0x47b5:0xfbcd);
    d.fillSprite(bg);
    d.setTextFont(1); d.setTextSize(2); d.setTextColor(ink,bg);
    d.drawString(code,7,5);
    d.setTextSize(1); d.setTextColor(muted,bg);
    d.drawRightString(src,232,4); d.drawRightString(state,232,14);
    d.setTextSize(strlen(price)>8?2:3); d.setTextColor(ink,bg);
    d.drawString(price,7,29);
    d.setTextSize(2); d.setTextColor(hue,bg); d.drawRightString(pct,232,34);
    d.drawFastHLine(8,75,224,0x1927);
    size_t n = strlen(points);
    for (size_t i=1; i<n; ++i) {
        int x=8+(i-1)*223/(n-1), y=93-(points[i-1]-'A');
        int x2=8+i*223/(n-1), y2=93-(points[i]-'A');
        d.drawLine(x,y,x2,y2,hue); d.drawLine(x,y+1,x2,y2+1,hue);
    }
    d.setTextSize(1); d.setTextColor(muted,bg);
    d.drawString(tm,8,99); d.drawRightString("A / D  SWITCH",232,99);
    int bar = mic ? 0x0612 : speaker ? 0x237f : alert ? 0xfc65 : 0x29ca;
    d.fillRoundRect(5,112,230,20,5,bar);
    d.setTextColor(0xffff,bar); d.setTextSize(1);
    d.drawCenterString(!connected ? (radio::state()==3?"WIFI / WAIT MAC":radio::state()==2?"JOINING WIFI":radio::state()==-1?"CHECK WIFI":"USB OFFLINE") : alert && !mic && !speaker ? "ALERT   /   ENTER ACK" : status,120,118);
    d.pushSprite(0,0);
}
void stop(const char *why, bool notify = true) {
    if (mic || M5.Mic.isRunning()) M5.Mic.end();
    if (speaker) { M5.Speaker.stop(); M5.Speaker.end(); }
    if (buffered && began && !draining) elapsed = millis()-began;
    buffered = draining = dry = false;
    head = queued = 0;
    memset(fifo,0,sizeof(fifo));
    mic = speaker = finishing = false;
    memset(pcm,0,sizeof(pcm)); memset(compressed,0,sizeof(compressed)); memset(ascii,0,sizeof(ascii));
    if (notify) radio::link.printf("TL2 CANCEL %lu\n",(unsigned long)turn);
    label(why);
}
void info() {
    radio::link.printf("TL2 INFO %d %d %d %d %lu %lu %d %d %lu %lu 24000 %d %u %u %u %u %u %u %u %u %d %u %d 1 %u %u %u %d %d 1\n",hw,codec,matrix,screen,
                  (unsigned long)panels,(unsigned long)played,mic,speaker,
                  (unsigned long)turn,(unsigned long)ESP.getFreeHeap(),volume,
                  underruns,sentSamples,elapsed,peak,captureBlocks,capturePeak,(front&&back)?1u:0u,shown,radio::state(),radio::address(),radio::online?WiFi.RSSI():0,
                  (unsigned)agent.decisionCount,(unsigned)agent.result,(unsigned)recalls,recalling,(int)agent.plan);
}
void renderAudio(uint32_t now) {
    if (!buffered) return;
    if (!began && queued < 5 && !finishing) return;
    if (!began) {
        if (!M5.Speaker.begin()) { stop("SPEAKER ERROR"); return; }
        M5.Speaker.setVolume(volume);
        began=millis();
        label("SPEAKING   /   G0 STOP");
    }
    if (queued && M5.Speaker.isPlaying(0)<2) {
        unsigned count=lengths[head];
        if (M5.Speaker.playRaw(fifo[head],count,24000,false,1,0)) {
            sentSamples+=count;
            head=(head+1)%depth;
            --queued;
            ++played;
            dry=false;
        }
    } else if (!queued && !M5.Speaker.isPlaying(0)) {
        if (!finishing) {
            if (!dry) { ++underruns; dry=true; }
        } else if (!draining) {
            tailAt=now;
            elapsed=now-began;
            draining=true;
        } else if (now-tailAt>=65) {
            stop("HOLD G0 TO TALK",false);
            radio::link.printf("TL2 DONE %lu\n",(unsigned long)turn);
        }
    }
}
void command(char* s) {
    if (!strncmp(s,"TL2 A ",6)) { agentCommand(s+6);return; }
    if (!strncmp(s,"TL2 F ",6)) { bitmap(s); return; }
    if (!strcmp(s,"TL2 LCD")) {
        radio::link.printf("TL2 SIZE %d %d %d %d %d %d\n",M5.Display.width(),M5.Display.height(),
          M5.Display.getRotation(),canvas.width(),canvas.height(),volume); return;
    }
    if (!strcmp(s,"TL2 ?")) { info(); return; }
    if (!strncmp(s,"TL2 D ",6) && strlen(s+6)<sizeof(panel)) {
        if (strcmp(panel,s+6)) { strcpy(panel,s+6); dirty=true; }
        radio::link.println("TL2 OK"); return;
    }
    if (!strncmp(s,"TL2 V ",6)) {
        bool on = s[6]=='1';
        if (!on && enabled) stop("VOICE OFF");
        enabled=on;
        if (!mic && !speaker && strlen(s)>8 && strcmp(status,s+8)) label(s+8);
        radio::link.println("TL2 OK"); return;
    }
    if (!strcmp(s,"TL2 STOP")) { stop("CANCELLED",false); radio::link.println("TL2 OK"); return; }
    if (!strcmp(s,"TL2 FIN")) { finishing = true; radio::link.println("TL2 OK"); return; }
    if (!strncmp(s,"TL2 B ",6)) {
        char* data=nullptr;
        unsigned long id=strtoul(s+6,&data,10);
        if (!enabled || !codec || mic || pressed || id!=turn || *data!=' ' ||
            (speaker && (!buffered || finishing))) {
            radio::link.println("TL2 BUF DROP"); return;
        }
        if (queued >= depth-3) { radio::link.println("TL2 BUF WAIT"); return; }
        unsigned tail=(head+queued)%depth;
        size_t size=0; ++data;
        if (mbedtls_base64_decode((uint8_t*)fifo[tail],sizeof(fifo[tail]),&size,
             (const unsigned char*)data,strlen(data)) || !size || (size&1)) {
            radio::link.println("TL2 BUF DROP"); return;
        }
        if (!speaker) {
            buffered=speaker=true; finishing=draining=dry=false;
            began=elapsed=sentSamples=underruns=peak=0;
            label("BUFFERING");
        }
        lengths[tail]=size/2;
        for (unsigned i=0;i<size/2;i++) {
            unsigned v=abs((int)fifo[tail][i]); if(v>peak) peak=v;
        }
        ++queued; lastAudio=millis();
        radio::link.printf("TL2 BUF OK %u\n",queued);
        return;
    }
    if (!strncmp(s,"TL2 P ",6)) {
        char* data = nullptr;
        unsigned long id=strtoul(s+6,&data,10);
        if (buffered || !enabled || !codec || mic || id!=turn || *data!=' ' || pressed) {
            radio::link.println("TL2 BUF DROP"); return;
        }
        if (speaker && M5.Speaker.isPlaying(0)>=2) { radio::link.println("TL2 BUF WAIT"); return; }
        size_t n=0; ++data;
        if (mbedtls_base64_decode(compressed,block,&n,(const unsigned char*)data,strlen(data)) || !n) {
            radio::link.println("TL2 BUF DROP"); return;
        }
        if (!speaker) {
            if (!M5.Speaker.begin()) { radio::link.println("TL2 BUF DROP"); label("SPEAKER ERROR"); return; }
            M5.Speaker.setVolume(volume);
            speaker=true; finishing=false; slot=0;
            label("SPEAKING   /   G0 STOP");
        }
        for (size_t i=0;i<n;i++) pcm[slot][i]=decode(compressed[i]);
        bool ok=M5.Speaker.playRaw(pcm[slot],n,16000,false,1,0);
        if (ok) { slot=(slot+1)%3; ++played; lastAudio=millis(); }
        radio::link.println(ok ? "TL2 BUF OK" : "TL2 BUF WAIT");
        return;
    }
    radio::link.println("TL2 ERR");
}
void capture() {
    if (M5.Mic.isRecording()>=pending) return;
    ++captureBlocks;
    for (int i=0;i<block;i++) {
        unsigned v=abs((int)pcm[slot][i]);
        if(v>capturePeak) capturePeak=v;
        compressed[i]=encode(pcm[slot][i]);
    }
    size_t n=0;
    if (mbedtls_base64_encode(ascii,sizeof(ascii),&n,compressed,block)) {stop("AUDIO ERROR"); return;}
    ascii[n]=0;
    radio::link.printf("TL2 MIC %lu %lu %s\n",(unsigned long)turn,(unsigned long)packets++,ascii);
    if (!M5.Mic.record(pcm[slot],block,16000)) { stop("MIC ERROR"); return; }
    slot=(slot+1)%2;
}
void poll(uint32_t now, bool connected, bool quiet, bool alert, uint32_t& count) {
    static bool prevConn, prevAlert;
    localQuiet=quiet; localBusy=alert;
    bool was=agent.running;
    agent.expired(now);
    if (was!=agent.running) dirty=true;
    if (recalling && (!agent.valid || now-recallAt>=18000 || mic || speaker || alert)) {
        recalling=false;dirty=true;
    }
    if (!connected && agent.running) agent.cancel();
    if (prevConn!=connected || prevAlert!=alert) { dirty=true; prevConn=connected; prevAlert=alert; }
    if ((!connected || quiet) && (mic || speaker)) stop("STOPPED");
    if (!connected) { enabled=false; entry.active=false; }
    if (entry.active && now-entry.at>=45000) edit(27,now);
    bool down=digitalRead(0)==LOW;
    if (down!=raw) { raw=down; change=now; }
    if (!raw && now-change>35) armed=true;
    if (armed && raw!=pressed && now-change>=30) {
        pressed=raw;
        if (pressed) {
            if (entry.active) edit(27,now);
            if (recalling) { recalling=false; dirty=true; }
            consumed=speaker || !connected;
            if (speaker) { stop("CANCELLED"); ++turn; }
            start=now;
        } else {
            ++count; lastRelease=now;
            if (mic) {
                stop("THINKING",false);
                radio::link.printf("TL2 END %lu %lu\n",(unsigned long)turn,(unsigned long)packets);
            } else if (!consumed && connected) radio::link.printf("TL1 KEY %lu why\n",(unsigned long)count);
        }
    }
    if (pressed && down && !consumed && now-start>=330) {
        consumed=true;
        if (!enabled || !connected || quiet || !codec) label("VOICE NOT READY");
        else {
            ++turn; slot=0; packets=0; capturePeak=captureBlocks=0; pending=2;
            M5.Speaker.end();
            mic=M5.Mic.begin();
            if (mic && M5.Mic.record(pcm[0],block,16000) && M5.Mic.record(pcm[1],block,16000)) {
                label("LISTENING   /   RELEASE");
                radio::link.printf("TL2 START %lu\n",(unsigned long)turn);
            } else stop("MIC ERROR");
        }
    }
    if (mic) {
        if (now-start>=15330) stop("TIME LIMIT");
        else if (down) capture();
    }
    if (buffered) {
        if (now-lastAudio>2100) stop("AUDIO TIMEOUT");
        else renderAudio(now);
    } else if (speaker && ((finishing && !M5.Speaker.isPlaying()) || now-lastAudio>2100)) {
        stop("HOLD G0 TO TALK",false); radio::link.printf("TL2 DONE %lu\n",(unsigned long)turn);
    }
    if (!mic && matrix && now-lastKey>=45) {
        lastKey=now;
        M5Cardputer.update();
        auto& k=M5Cardputer.Keyboard;
        if (k.isChange() && k.isPressed()) {
            auto& state=k.keysState();
            if (connected && entry.active) {
                if (state.esc) edit(27,now);
                else if (state.enter) edit('\r',now);
                else if (state.del || state.backspace) edit('\b',now);
                else if (state.word.size()==1) edit(state.word[0],now);
                draw(now,connected,alert);
                return;
            }
            if (connected && !speaker && !mic && !agent.running) {
                if (k.isKeyPressed('/')) {
                    recalling=false; entry.start(now); radio::link.println("TL2 EDIT _");
                } else if (state.enter && !recalling) radio::link.println("TL2 PAGE !");
                if (k.isKeyPressed('n')) radio::link.println("TL2 EDGE PEERS");
                if (k.isKeyPressed('m')) radio::link.println("TL2 EDGE NEWS");
                if (k.isKeyPressed('v')) radio::link.println("TL2 EDGE READ");
            }
            if (k.isKeyPressed('i')) {
                if (!recall(now)) label("NO RECENT QQQ");
            } else {
                if (recalling) { recalling=false;dirty=true; }
                if (k.isKeyPressed('b')) {
                    if (connected) {
                        uint32_t id=research();
                        if (id) radio::link.printf("TL2 EDGE QUOTE %u\n",(unsigned)id);
                    } else if (!recall(now)) label("OFFLINE");
                }
            }
            if (k.isKeyPressed('x')) { agent.cancel(); dirty=true; }
            for (char v : "1234567890wszertfghjkl") {
                if (v && k.isKeyPressed(v)) { radio::link.printf("TL2 PAGE %c\n",v); break; }
            }
            if (k.isKeyPressed('a') || k.isKeyPressed('d')) radio::link.printf("TL2 NAV %s\n", k.isKeyPressed('a')?"-1":"1");
            if (k.isKeyPressed('+') || k.isKeyPressed('=') || k.isKeyPressed('-')) {
                volume=constrain(volume+(k.isKeyPressed('-')?-12:12),20,152);
                M5.Speaker.setVolume(volume);
                char temp[24];
                snprintf(temp,sizeof(temp),"VOLUME %d",volume);
                label(temp);
            }
            if (k.isKeyPressed('q')) radio::link.println("TL2 MUTE");
            if (k.isKeyPressed('x')) { if(connected) radio::link.println("TL2 PAGE x"); stop("CANCELLED"); ++turn; }
        }
    }
    draw(now,connected,alert);
}
}  // namespace adv
