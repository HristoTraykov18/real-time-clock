// Stand-in for the firmware's Globals.h in the native tests: the parts NetworkUtils.cpp and DisplayUtils.cpp use,
// with simulated time, files, Wi-Fi and display.
#pragma once
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <map>
#include <vector>

#define F(x) x
typedef uint8_t byte;

extern unsigned long mock_millis;
void mock_advance(unsigned long ms); // Advances the simulated time and fires due events (test_main.cpp)
inline unsigned long millis() { return mock_millis; }
inline void delay(unsigned long ms) { mock_advance(ms); }
inline void yield() {}

struct MockSerial {
  template <typename T> void print(T) {}
  template <typename T> void println(T) {}
  void println() {}
  template <typename... A> void printf(const char*, A...) {}
};
extern MockSerial Serial;

// ---- File system ----
extern std::map<std::string, std::string> mock_files;
class File {
 public:
  File() = default;
  File(const std::string& p, bool w) : path(p), valid(true) { if (w) mock_files[p] = ""; }
  explicit operator bool() const { return valid; }
  int read(uint8_t* b, size_t n) {
    const std::string& s = mock_files[path]; size_t k = s.size() - pos < n ? s.size() - pos : n;
    memcpy(b, s.data() + pos, k); pos += k; return (int)k;
  }
  size_t write(const uint8_t* b, size_t n) { mock_files[path].append((const char*)b, n); return n; }
  void close() { valid = false; }
 private:
  std::string path; bool valid = false; size_t pos = 0;
};
struct MockFS {
  bool exists(const char* p) { return mock_files.count(p) > 0; }
  File open(const char* p, const char* mode) {
    bool w = mode[0] == 'w';
    if (!w && !exists(p)) return File();
    return File(p, w);
  }
};
extern MockFS LittleFS;

// ---- RTC ----
struct DateTime {
  uint32_t t;
  DateTime(uint32_t v = 0) : t(v) {}
  uint8_t hour() const { return (t / 3600) % 24; }
  uint8_t minute() const { return (t / 60) % 60; }
  uint8_t day() const { return 1; }
  uint8_t month() const { return 1; }
  uint16_t year() const { return 2026; }
  uint8_t dayOfTheWeek() const { return 0; }
};
struct MockRtc { uint32_t t = 0; DateTime now() { return DateTime(t); } };
extern MockRtc rtc;

// ---- Wi-Fi ----
typedef int wl_status_t;
constexpr wl_status_t WL_NO_SSID_AVAIL = 1, WL_CONNECTED = 3, WL_DISCONNECTED = 6;
struct IPAddress { uint32_t a = 0; bool operator!=(const IPAddress& o) const { return a != o.a; } };
struct MockWiFi {
  wl_status_t st = WL_DISCONNECTED;
  int begins = 0, disconnects = 0;
  long connect_after_ms = -1;          // >= 0: a begin() connects after this long
  unsigned long connect_due = 0; bool pending = false;
  uint8_t bssid_[6] = {1, 2, 3, 4, 5, 6};
  wl_status_t status() { return st; }
  std::string begin_ssid, begin_pass; int32_t begin_channel = -1; bool begin_with_bssid = false; // Last begin()
  int softap_channel = -1;             // Channel of the last softAP()
  void begin(const char* ssid, const char* pass, int32_t channel = 0, const uint8_t* bssid = nullptr) {
    begins++; st = WL_DISCONNECTED;
    begin_ssid = ssid; begin_pass = pass; begin_channel = channel; begin_with_bssid = bssid != nullptr;
    if (connect_after_ms >= 0) { pending = true; connect_due = mock_millis + connect_after_ms; }
  }
  bool disconnect(bool = false) { disconnects++; pending = false; st = WL_DISCONNECTED; return true; }
  int32_t channel() { return 6; }
  uint8_t* BSSID() { return bssid_; }
  int hostByName(const char*, IPAddress&) { return 0; }
  bool softAP(const char*, const char*, int channel, int, int) { softap_channel = channel; return true; }
  int softAPgetStationNum() { return 0; }
};
extern MockWiFi WiFi;
struct MockUdp {
  int parsePacket() { return 0; } int available() { return 0; } int read() { return 0; }
  int read(uint8_t*, size_t) { return 0; } IPAddress remoteIP() { return {}; }
  void beginPacket(IPAddress, int) {} void write(const uint8_t*, size_t) {} void endPacket() {}
};
extern MockUdp udp;
struct MockServer { void stop() {} };
extern MockServer softwareUpdateServer;

// ---- TM1637 ----
struct MockTm1637 {
  std::vector<uint8_t> last_segments; int brightness = -1; int segment_writes = 0;
  void setBrightness(uint8_t b, bool = true) { brightness = b; }
  void setSegments(const uint8_t s[], uint8_t n = 4, uint8_t = 0) { last_segments.assign(s, s + n); segment_writes++; }
  void showNumber(uint16_t, uint8_t = 0, bool = false, uint8_t = 4, uint8_t = 0) {}
};
extern MockTm1637 tm1637;

// ---- Constants and globals of the real Globals.h used by the two files ----
constexpr bool DEBUG_MESSAGES = true;
constexpr const char* CREDS_FILE = "/creds.txt";
constexpr const char* ESP_SSID = "Test";
constexpr const char* ESP_PASS = "Test1234";
constexpr const char* EU_NTP_SERVER_1 = "pool";
constexpr unsigned long AP_CONNECTION_TIMEOUT = 610000UL;
constexpr int LIGHT_LEVELS[][2] = { {0, 0}, {100, 3}, {500, 7} };
constexpr uint8_t LIGHT_LEVELS_COUNT = 3;
constexpr uint8_t DEFAULT_BRIGHTNESS = 2;
constexpr bool HAS_BRIGHTNESS_MODULE = false;
constexpr bool HAS_TEMPERATURE_MODULE = false;
inline void autoSetBrightness() {}
inline void printCurrentTimeOrTemperature() {}

inline volatile bool ap_station_associated = false;
inline volatile uint16_t sta_disconnect_count = 0;
inline unsigned long last_http_activity_ms = 0;
inline unsigned long radio_settle_until_ms = 0;
inline bool display_client_connected = false;
inline bool software_update_server_active = false;
inline bool connected_to_ntp = false;
inline int8_t timezone_offset = 2;
inline uint8_t display_brightness = DEFAULT_BRIGHTNESS;
inline uint8_t last_display_brightness = DEFAULT_BRIGHTNESS;
inline bool auto_brightness = true;
inline int8_t blink_count = 0;
inline bool work_mode_is_timer = false;
inline uint8_t second_now = 0, last_second = 0, timer_status = 0;
inline int32_t timer_duration = 0;
