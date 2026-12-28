#ifdef TICKER_ADV
#include "adv.hpp"
#define REPLY radio::link
#else
#define REPLY Serial
#endif
#include <Arduino.h>
#include <driver/gpio.h>
#include <driver/rmt.h>
#include "signal.h"

namespace {
constexpr auto Tx = RMT_CHANNEL_0;
constexpr auto Power = GPIO_NUM_38;
Signal lamp;
Button key;
uint32_t lastRx, lastFrame, frames, errors, phase;
bool linked, ready;
#ifdef TICKER_ADV
char line[2660];
#else
char line[64];
#endif
size_t pos;
bool discard;

bool initLight() {
    if (gpio_set_direction(Power, GPIO_MODE_INPUT_OUTPUT) != ESP_OK ||
        gpio_set_level(Power, 1) != ESP_OK) return false;
    delay(10);
    rmt_config_t cfg = RMT_DEFAULT_CONFIG_TX(GPIO_NUM_21, Tx);
    cfg.clk_div = 2;
    return rmt_config(&cfg) == ESP_OK && rmt_driver_install(Tx, 0, 0) == ESP_OK;
}

bool sendPixel(int r, int g, int b) {
    const uint32_t grb = (g << 16) | (r << 8) | b;
    rmt_item32_t bits[24]{};
    for (int i = 0; i < 24; ++i) {
        bool one = grb & (1u << (23 - i));
        bits[i].level0 = 1;
        bits[i].duration0 = one ? 36 : 13;
        bits[i].duration1 = one ? 14 : 37;
    }
    return rmt_write_items(Tx, bits, 24, true) == ESP_OK;
}

void command(uint32_t now, char *line) {
#ifdef TICKER_ADV
    if (!strncmp(line,"TL2 ",4)) { adv::command(line); return; }
#endif
    if (!strcmp(line, "TL1 ?")) {
        #ifdef TICKER_ADV
        REPLY.printf("TL1 HELLO cardputer-adv 2 %lu %lu %lu %d %d\n",
#else
        REPLY.printf("TL1 HELLO stamp-s3a 1 %lu %lu %lu %d %d\n",
#endif
                      (unsigned long)frames, (unsigned long)errors, (unsigned long)key.count,
                      linked, gpio_get_level(Power));
    } else {
        int oldMode = lamp.mode;
        if (!lamp.parse(line)) {
            REPLY.println("TL1 ERR");
            return;
        }
        if (!linked || oldMode != lamp.mode) phase = now;
        linked = true;
        lastRx = now;
        REPLY.printf("TL1 OK %d\n", lamp.seq);
    }
}

void receive(uint32_t now) {
    for (int budget = sizeof(line)*2; budget && Serial.available(); --budget) {
        int c = Serial.read();
        if (c == '\n') {
            line[pos] = 0;
#ifdef TICKER_ADV
            if (!discard && !strncmp(line,"TL3 ",4)) {
                radio::provision(line);
                mbedtls_platform_zeroize(line,sizeof(line));
            } else if (!radio::selected)
#endif
            {
                if (discard) Serial.println("TL1 ERR");
                else if (pos) command(now,line);
            }
            pos = 0;
            discard = false;
        } else if (c < 32 || c > 126 || pos >= sizeof line - 1) discard = true;
        else if (!discard) line[pos++] = char(c);
    }
}
}  // namespace

void setup() {
    pinMode(0, INPUT_PULLUP);
#ifdef TICKER_ADV
    Serial.setRxBufferSize(6144);
    Serial.setTxBufferSize(8192);
#endif
    Serial.begin(115200);
#ifdef TICKER_ADV
    adv::init();
    radio::init();
    pinMode(0, INPUT_PULLUP);
#endif
    Serial.setTxTimeoutMs(5);
    ready = initLight();
    if (!ready) ++errors;
}

void loop() {
    uint32_t now = millis();
    if (expired(now, lastRx)) linked = false;
    receive(now);
#ifdef TICKER_ADV
    static bool wireless;
    radio::poll([](char* s){ command(millis(),s); });
    if (wireless!=radio::selected) {
        wireless=radio::selected;
        if (adv::mic || adv::speaker) adv::stop("LINK CHANGE",false);
        if (!wireless) linked=false;
        adv::dirty=true;
    }
    adv::poll(millis(),linked,lamp.mode==0,lamp.mode==2,key.count);
#else
    auto action = key.update(digitalRead(0) == LOW, now);
    if (action != Gesture::None) {
        REPLY.printf("TL1 KEY %lu %s\n", (unsigned long)key.count,
                      action == Gesture::Quiet ? "quiet" : "why");
    }
#endif
    if (ready && now - lastFrame >= 20) {
        lastFrame = now;
        // Stop showing old direction after loss of the host heartbeat.
        float k = lamp.level(now - phase);
        bool ok = linked ? sendPixel(roundf(lamp.r * k), roundf(lamp.g * k), roundf(lamp.b * k))
                         : sendPixel(0, 0, 0);
        if (ok) ++frames;
        else ++errors;
    }
    delay(2);
}
