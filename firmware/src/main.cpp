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
char line[64];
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

void command(uint32_t now) {
    if (!strcmp(line, "TL1 ?")) {
        Serial.printf("TL1 HELLO stamp-s3a 1 %lu %lu %lu %d %d\n",
                      (unsigned long)frames, (unsigned long)errors, (unsigned long)key.count,
                      linked, gpio_get_level(Power));
    } else {
        int oldMode = lamp.mode;
        if (!lamp.parse(line)) {
            Serial.println("TL1 ERR");
            return;
        }
        if (!linked || oldMode != lamp.mode) phase = now;
        linked = true;
        lastRx = now;
        Serial.printf("TL1 OK %d\n", lamp.seq);
    }
}

void receive(uint32_t now) {
    for (int budget = 96; budget && Serial.available(); --budget) {
        int c = Serial.read();
        if (c == '\n') {
            line[pos] = 0;
            if (discard) Serial.println("TL1 ERR");
            else if (pos) command(now);
            pos = 0;
            discard = false;
        } else if (c < 32 || c > 126 || pos >= sizeof line - 1) discard = true;
        else if (!discard) line[pos++] = char(c);
    }
}
}  // namespace

void setup() {
    pinMode(0, INPUT_PULLUP);
    Serial.begin(115200);
    Serial.setTxTimeoutMs(5);
    ready = initLight();
    if (!ready) ++errors;
}

void loop() {
    uint32_t now = millis();
    if (expired(now, lastRx)) linked = false;
    receive(now);
    auto action = key.update(digitalRead(0) == LOW, now);
    if (action != Gesture::None) {
        Serial.printf("TL1 KEY %lu %s\n", (unsigned long)key.count,
                      action == Gesture::Quiet ? "quiet" : "why");
    }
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
