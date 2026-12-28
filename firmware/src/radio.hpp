#pragma once
// Cardputer is a station and a single-client TLS server. Pairing commands only
// arrive on the physical USB link. No AP, account credentials or cloud relay.
#include <WiFi.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <mbedtls/ssl.h>
#include <mbedtls/net_sockets.h>
#include <mbedtls/base64.h>
#include <mbedtls/platform_util.h>
#include <fcntl.h>
#include <esp_wifi.h>

namespace radio {
struct Profile { char ssid[33], password[64], name[20]; uint8_t key[32]; };
static Profile profile;
static WiFiServer server(8782,1);
static WiFiClient client;
static mbedtls_ssl_config cfg;
static mbedtls_ssl_context ssl;
static mbedtls_net_context net;
static bool listening, allocated, secure, selected, online, scanning, pendingSave;
static uint32_t started, received, attempt, lastTry;
static int fault, tlsError;
static unsigned accepts, handshakes;
// Retain the last failure through automatic retries. Never log credentials.
static volatile int reason;
static volatile bool associated;
static void networkEvent(arduino_event_id_t event, arduino_event_info_t info) {
    if (event==ARDUINO_EVENT_WIFI_STA_CONNECTED) { associated=true; reason=0; }
    if (event==ARDUINO_EVENT_WIFI_STA_GOT_IP) { associated=true; reason=0; }
    if (event==ARDUINO_EVENT_WIFI_STA_DISCONNECTED) {
        associated=false;
        int code=info.wifi_sta_disconnected.reason;
        if (code!=WIFI_REASON_ASSOC_LEAVE) reason=code;
    }
}
static char incoming[2660];
static size_t used;
static int randomBytes(void*, unsigned char* out, size_t n) {
    esp_fill_random(out,n); return 0;
}
static void release() {
    if (allocated) {
        mbedtls_ssl_free(&ssl);
        mbedtls_ssl_config_free(&cfg);
        client.stop();
    }
    allocated=secure=selected=false;
    used=0;
}
static void shutdown() {
    release();
    if (listening) { server.end(); MDNS.end(); listening=false; }
    WiFi.scanDelete(); scanning=false;
    if (WiFi.getMode()!=WIFI_OFF) WiFi.disconnect(false,false);
    online=false;
}
static void join() {
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(false);
    WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN);
    WiFi.setSortMethod(WIFI_CONNECT_AP_BY_SIGNAL);
    WiFi.setMinSecurity(WIFI_AUTH_WPA2_PSK);
    if (WiFi.begin(profile.ssid,profile.password)==WL_CONNECT_FAILED) reason=500;
    attempt=millis();
}
static void init() {
    WiFi.onEvent(networkEvent);
    Preferences p;
    if (p.begin("tlwifi",true)) {
        bool ok=p.getBytesLength("sta")==sizeof(profile) &&
          p.getBytes("sta",&profile,sizeof(profile))==sizeof(profile);
        p.end();
        if (ok && profile.ssid[0] && !profile.ssid[32] && !profile.password[63] && !profile.name[19]) join();
        else mbedtls_platform_zeroize(&profile,sizeof(profile));
    }
}
static uint32_t address() { return online ? (uint32_t)WiFi.localIP() : 0; }
static int state() {
    return fault ? fault : selected ? 4 : online ? 3 : scanning ? 1 : !profile.ssid[0] ? 0 :
      associated ? (millis()-attempt<17000 ? 5 : -3) :
      reason ? -1000-reason : millis()-attempt<17000 ? 2 : -1;
}
static bool b64(char *word, void* buf, size_t maxlen, size_t minlen) {
    size_t n=0;
    return word && !mbedtls_base64_decode((uint8_t*)buf,maxlen,&n,(uint8_t*)word,strlen(word))
        && n>=minlen && (minlen==32 && maxlen==32 ? true : !memchr(buf,0,n));
}
static void provision(char* line) {
    if (!strcmp(line,"TL3 DIAG")) {
        // Only on physical USB. No peer IDs, credentials, or network addresses.
        Serial.printf("TL3 R STAT %u %u %d %u\n",accepts,handshakes,tlsError,ESP.getMaxAllocHeap());
    } else if (!strncmp(line,"TL3 JOIN ",9)) {
        Profile next={};
        char* ctx=nullptr;
        auto name=strtok_r(line+9," ",&ctx);
        auto ssid=strtok_r(nullptr," ",&ctx);
        auto pass=strtok_r(nullptr," ",&ctx);
        auto key=strtok_r(nullptr," ",&ctx);
        if (!name || strlen(name)!=15 || strspn(name,"tl-abcdef0123456789")!=15 ||
            !b64(ssid,next.ssid,32,1) || !b64(pass,next.password,63,8) ||
            !b64(key,next.key,32,32)) {
            Serial.println("TL3 R ERROR");
        } else {
            shutdown();
            strcpy(next.name,name);
            profile=next; pendingSave=true; fault=0; reason=0; associated=false;
            join();
            Serial.println("TL3 R OK");
        }
        mbedtls_platform_zeroize(&next,sizeof(next));
    } else if (!strcmp(line,"TL3 CLEAR")) {
        shutdown();
        mbedtls_platform_zeroize(&profile,sizeof(profile)); pendingSave=false; fault=0;
        WiFi.mode(WIFI_OFF);
        Preferences p;
        bool ok=p.begin("tlwifi",false) && p.clear(); p.end();
        Serial.println(ok?"TL3 R OK":"TL3 R ERROR");
    } else if (!strcmp(line,"TL3 SCAN") && !online) {
        WiFi.persistent(false); WiFi.mode(WIFI_STA);
        if (profile.ssid[0]) WiFi.disconnect(false,false);
        scanning=true; attempt=millis();
        WiFi.scanNetworks(true,false,false,200);
        Serial.println("TL3 R OK");
    } else if (!strcmp(line,"TL3 LIST") && scanning) {
        int n=WiFi.scanComplete();
        if (n==WIFI_SCAN_RUNNING && millis()-attempt<8000) {
            Serial.println("TL3 R WAIT"); return;
        }
        Serial.print("TL3 R LIST");
        int count=0;
        for (int i=0;i<n && count<18;i++) {
            auto auth=WiFi.encryptionType(i);
            if (auth!=WIFI_AUTH_WPA2_PSK && auth!=WIFI_AUTH_WPA_WPA2_PSK &&
                auth!=WIFI_AUTH_WPA2_WPA3_PSK && auth!=WIFI_AUTH_WPA3_PSK) continue;
            auto s=WiFi.SSID(i);
            if (!s.length()) continue;
            uint8_t text[48]; size_t len=0;
            if (!mbedtls_base64_encode(text,sizeof(text),&len,(uint8_t*)s.c_str(),s.length())) {
                Serial.printf(" %s",text); count++;
            }
        }
        Serial.println();
        WiFi.scanDelete(); scanning=false;
        if (profile.ssid[0]) join(); else WiFi.mode(WIFI_OFF);
    } else Serial.println("TL3 R ERROR");
}
static bool acceptClient() {
    client=server.available();
    if (client.fd()<0) return false;
    ++accepts; started=received=millis(); allocated=true;
    net.fd=client.fd();
    mbedtls_ssl_init(&ssl); mbedtls_ssl_config_init(&cfg);
    if (mbedtls_net_set_nonblock(&net) ||
        mbedtls_ssl_config_defaults(&cfg,MBEDTLS_SSL_IS_SERVER,MBEDTLS_SSL_TRANSPORT_STREAM,MBEDTLS_SSL_PRESET_DEFAULT)) return false;
    static const int suites[]={MBEDTLS_TLS_PSK_WITH_AES_128_GCM_SHA256,0};
    mbedtls_ssl_conf_ciphersuites(&cfg,suites);
    mbedtls_ssl_conf_min_version(&cfg,MBEDTLS_SSL_MAJOR_VERSION_3,MBEDTLS_SSL_MINOR_VERSION_3);
    mbedtls_ssl_conf_rng(&cfg,randomBytes,nullptr);
    if (mbedtls_ssl_conf_psk(&cfg,profile.key,sizeof(profile.key),(const uint8_t*)"tl3",3) ||
        mbedtls_ssl_setup(&ssl,&cfg)) return false;
    mbedtls_ssl_set_bio(&ssl,&net,mbedtls_net_send,mbedtls_net_recv,nullptr);
    return true;
}
static bool wait(int r) { return r==MBEDTLS_ERR_SSL_WANT_READ || r==MBEDTLS_ERR_SSL_WANT_WRITE; }
static void poll(void (*consume)(char*)) {
    if (!profile.ssid[0] || scanning) return;
    uint32_t now=millis();
    online=WiFi.status()==WL_CONNECTED && (uint32_t)WiFi.localIP();
    if (!online) {
        if (listening) { release(); server.end(); MDNS.end(); listening=false; }
        if (now-attempt>30000) {
            WiFi.disconnect(false,false);
            join();
        }
        return;
    }
    if (!listening) {
        MDNS.begin(profile.name);
        server.begin(); server.setNoDelay(true); listening=true;
    }
    if (!allocated) {
        if (now-lastTry<450 || !server.hasClient()) return;
        lastTry=now;
        if (!acceptClient()) { tlsError=-1; release(); return; }
    }
    if (!secure) {
        int r=mbedtls_ssl_handshake(&ssl);
        // Sample the clock after both timestamps. Using the earlier poll time
        // can underflow an unsigned delta on a tick during accept or handshake.
        if (r) {
            if (!wait(r) || millis()-started>3000) { tlsError=r; release(); }
            return;
        }
        ++handshakes; tlsError=0;
        secure=true; received=millis();
    }
    if (millis()-received>5200) { release(); return; }
    for (int i=0;i<4;i++) {
        uint8_t buf[900];
        int n=mbedtls_ssl_read(&ssl,buf,sizeof(buf));
        if (wait(n)) return;
        if (n<=0) { tlsError=n; release(); return; }
        received=millis();
        for (int j=0;j<n;j++) {
            char c=buf[j];
            if (c=='\n') {
                incoming[used]=0;
                if ((!selected && strcmp(incoming,"TL1 ?")) || !strncmp(incoming,"TL3 ",4)) {release();return;}
                if (pendingSave) {
                    Preferences p;
                    if (!p.begin("tlwifi",false) || p.putBytes("sta",&profile,sizeof(profile))!=sizeof(profile)) {
                        fault=-2; p.end(); release(); return;
                    }
                    p.end(); pendingSave=false;
                }
                selected=true;
                consume(incoming); used=0;
                if (!selected) return;
            } else if (c<32 || c>126 || used>=sizeof(incoming)-1) {release();return;}
            else incoming[used++]=c;
        }
    }
}
class Link:public Print {
 public:
    size_t write(uint8_t b) override {return write(&b,1);}
    size_t write(const uint8_t* bytes,size_t n) override {
        if (!selected) return Serial.write(bytes,n);
        int r=mbedtls_ssl_write(&ssl,bytes,n);
        if (r!=(int)n) {tlsError=r;release();return 0;}
        return n;
    }
    size_t println(const char* s) {return printf("%s\n",s);}
};
static Link link;
}
