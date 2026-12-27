// Shared by the board test folders: saves the board state the tests change (RTC time, settings file, creds.txt)
// and puts it back, plus helpers for the RTC, the files and Wi-Fi
#pragma once
#include <Arduino.h>
#include <unity.h>

#include "Globals.h"
#include "EspUtils.h"
#include "NetworkUtils.h"

// Test networks, permanently on: Test1 visible, Test2 hidden
constexpr const char* TEST1_SSID = "Test1";
constexpr const char* TEST2_SSID = "Test2";
constexpr const char* TEST_PASS = "Test1234";

inline bool rtc_ready = false;
inline bool fs_ready = false;

// Put back by restoreBoardState()
inline uint32_t saved_rtc_time = 0;
inline unsigned long saved_at_ms = 0;
inline String saved_settings;
inline String saved_creds;
inline bool settings_existed = false;
inline bool creds_existed = false;

inline uint32_t at(uint16_t year, uint8_t month, uint8_t day, uint8_t hour, uint8_t minute, uint8_t second = 0) {
  return DateTime(year, month, day, hour, minute, second).unixtime();
}

inline String readFile(const char* path) {
  if (!LittleFS.exists(path))
    return String();

  File f = LittleFS.open(path, "r");
  String text = f ? f.readString() : String();
  f.close();
  return text;
}

inline void writeFile(const char* path, const char* text) {
  File f = LittleFS.open(path, "w");
  f.print(text);
  f.close();
}

// The RTC keeps counting after it is set, so the time read back may be up to 2 seconds later
inline void assertRtcTime(uint32_t expected, const char* what) {
  const uint32_t now = rtc.now().unixtime();
  TEST_ASSERT_TRUE_MESSAGE(now >= expected && now <= expected + 2, what);
}

inline void requireRtc() { TEST_ASSERT_TRUE_MESSAGE(rtc_ready, "RTC (DS3231) not found on the I2C bus"); }
inline void requireFs() { TEST_ASSERT_TRUE_MESSAGE(fs_ready, "The file system could not be mounted"); }

// Starts the RTC and the file system and saves what the tests change
inline void saveBoardState() {
  delay(2000); // Time for the serial connection after the reset

  rtc_ready = rtc.begin();
  fs_ready = espFsBegin();

  if (rtc_ready) {
    saved_rtc_time = rtc.now().unixtime();
    saved_at_ms = millis();
  }

  if (fs_ready) {
    settings_existed = LittleFS.exists(SETTINGS_FILE);
    saved_settings = readFile(SETTINGS_FILE);
    creds_existed = LittleFS.exists(CREDS_FILE);
    saved_creds = readFile(CREDS_FILE);
  }
}

// Puts back the RTC time (plus the seconds the run took), the settings file and creds.txt
inline void restoreBoardState() {
  if (rtc_ready)
    rtc.adjust(DateTime(saved_rtc_time + (millis() - saved_at_ms) / 1000));

  if (!fs_ready)
    return;

  if (settings_existed)
    writeFile(SETTINGS_FILE, saved_settings.c_str());
  else
    LittleFS.remove(SETTINGS_FILE);

  if (creds_existed)
    writeFile(CREDS_FILE, saved_creds.c_str());
  else
    LittleFS.remove(CREDS_FILE);
}

// Starts Wi-Fi as the firmware's setup() does: station and soft access point, event handlers, NTP port
inline void startWifi() {
  WiFi.persistent(false);
  WiFi.setAutoReconnect(false);
  WiFi.mode(WIFI_AP_STA);
  espAttachWifiEventHandlers();
  initializeSoftAP();
  WiFi.disconnect();
  espSetWifiSleep(false);
  espSetCountry();
  udp.begin(2390);
}

// Disconnects the station and waits until the status shows it (at most 3 s)
inline void disconnectStation() {
  WiFi.disconnect();
  const unsigned long started = millis();

  while (WiFi.status() == WL_CONNECTED && millis() - started < 3000)
    delay(50);
}
