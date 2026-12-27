// Tests of NetworkUtils on the board: creds.txt, scans, connecting to the test networks, reconnecting and NTP.
// Needs Test1 (visible) and Test2 (hidden), password Test1234, with internet
#include "../board_test_helpers.h"
#include "NetworkUtils.h"

static const uint8_t SAMPLE_BSSID[6] = {0xAA, 0xBB, 0xCC, 0x01, 0x02, 0x03};

// Connects to Test1 unless already connected: the tests that need a connection do not depend on the order
static void requireTest1() {
  if (WiFi.status() != WL_CONNECTED || !currentSsidEquals(TEST1_SSID))
    TEST_ASSERT_EQUAL_MESSAGE(WL_CONNECTED, connectClockToNetwork(TEST1_SSID, TEST_PASS, false), "connect to Test1");
}


// ---- creds.txt ----

void test_parse_bssid() {
  uint8_t bssid[6];
  TEST_ASSERT_TRUE(parseBssid("AA:BB:CC:01:02:03", bssid));
  TEST_ASSERT_EQUAL_HEX8_ARRAY(SAMPLE_BSSID, bssid, 6);
  TEST_ASSERT_TRUE_MESSAGE(parseBssid("aa:bb:cc:01:02:03", bssid), "lower case");
  TEST_ASSERT_EQUAL_HEX8_ARRAY(SAMPLE_BSSID, bssid, 6);

  const char* const invalid[] = {"AA:BB:CC:01:02", "AA:BB:CC:01:02:03:04", "AA:BB:CC:01:02:0G", "", nullptr};

  for (const char* value : invalid)
    TEST_ASSERT_FALSE_MESSAGE(parseBssid(value, bssid), value ? value : "nullptr");
}

void test_network_info_layouts() {
  requireFs();
  char buf[128];
  const char* data[5];

  // rtc_setup's layout: SSID, password, hidden flag, no line break at the end
  writeFile(CREDS_FILE, "Home Wi-Fi\nsecret123\nfalse");
  TEST_ASSERT_TRUE(loadNetworkInfo(buf, sizeof(buf), data));
  TEST_ASSERT_EQUAL_STRING("Home Wi-Fi", data[0]);
  TEST_ASSERT_EQUAL_STRING("secret123", data[1]);
  TEST_ASSERT_EQUAL_STRING("false", data[2]);
  TEST_ASSERT_NULL_MESSAGE(data[3], "no channel");
  TEST_ASSERT_NULL_MESSAGE(data[4], "no BSSID");

  // A line break at the end gives an empty channel, which starts the soft access point on channel 0
  writeFile(CREDS_FILE, "Home Wi-Fi\nsecret123\nfalse\n");
  TEST_ASSERT_TRUE(loadNetworkInfo(buf, sizeof(buf), data));
  TEST_ASSERT_EQUAL_STRING_MESSAGE("", data[3], "trailing line break: empty channel field");

  // The firmware's own layout after a connection
  saveNetworkInfo("Test1", "Test1234", "false", 6, SAMPLE_BSSID);
  TEST_ASSERT_EQUAL_STRING("Test1\nTest1234\nfalse\n6\nAA:BB:CC:01:02:03", readFile(CREDS_FILE).c_str());
  TEST_ASSERT_TRUE(loadNetworkInfo(buf, sizeof(buf), data));
  TEST_ASSERT_EQUAL_STRING("6", data[3]);
  TEST_ASSERT_EQUAL_STRING("AA:BB:CC:01:02:03", data[4]);

  LittleFS.remove(CREDS_FILE);
  TEST_ASSERT_FALSE_MESSAGE(loadNetworkInfo(buf, sizeof(buf), data), "no creds.txt");
  TEST_ASSERT_NULL(data[0]);
}

void test_soft_ap_started() {
  TEST_ASSERT_EQUAL_STRING(ESP_SSID, WiFi.softAPSSID().c_str());
}


// ---- Scan and connect ----

void test_scan_finds_visible_networks_only() {
  bool needs_password = false;
  TEST_ASSERT_TRUE_MESSAGE(networkIsInRange(TEST1_SSID, &needs_password), "Test1 in range");
  TEST_ASSERT_TRUE_MESSAGE(needs_password, "Test1 needs a password");
  TEST_ASSERT_FALSE_MESSAGE(networkIsInRange(TEST2_SSID), "hidden Test2 not found by name");
  TEST_ASSERT_FALSE_MESSAGE(networkIsInRange("Test0"), "Test0 does not exist");

  needs_password = true;
  TEST_ASSERT_FALSE(networkIsInRange(nullptr, &needs_password));
  TEST_ASSERT_FALSE_MESSAGE(needs_password, "reset for an invalid name");
  TEST_ASSERT_FALSE(networkIsInRange(""));
  TEST_ASSERT_FALSE_MESSAGE(networkIsInRange("123456789012345678901234567890123"), "33 characters");
}

void test_wrong_password_is_not_saved() {
  requireFs();
  disconnectStation();
  LittleFS.remove(CREDS_FILE);

  TEST_ASSERT_NOT_EQUAL(WL_CONNECTED, connectClockToNetwork(TEST1_SSID, "WrongPass1", false));
  TEST_ASSERT_FALSE_MESSAGE(LittleFS.exists(CREDS_FILE), "a failed connection saves nothing");
  disconnectStation();
}

void test_connect_saves_network_info() {
  requireFs();
  disconnectStation();
  TEST_ASSERT_EQUAL(WL_CONNECTED, connectClockToNetwork(TEST1_SSID, TEST_PASS, false));
  TEST_ASSERT_TRUE(currentSsidEquals(TEST1_SSID));
  TEST_ASSERT_FALSE(currentSsidEquals(TEST2_SSID));
  TEST_ASSERT_FALSE(currentSsidEquals(nullptr));

  char buf[128];
  const char* data[5];
  uint8_t bssid[6];
  TEST_ASSERT_TRUE(loadNetworkInfo(buf, sizeof(buf), data));
  TEST_ASSERT_EQUAL_STRING(TEST1_SSID, data[0]);
  TEST_ASSERT_EQUAL_STRING(TEST_PASS, data[1]);
  TEST_ASSERT_EQUAL_STRING("false", data[2]);
  TEST_ASSERT_EQUAL_INT_MESSAGE(WiFi.channel(), atoi(data[3]), "channel of the connection");
  TEST_ASSERT_TRUE(parseBssid(data[4], bssid));
  TEST_ASSERT_EQUAL_HEX8_ARRAY_MESSAGE(WiFi.BSSID(), bssid, 6, "BSSID of the connection");

  const unsigned long started = millis();
  TEST_ASSERT_EQUAL(WL_CONNECTED, connectClockToNetwork(TEST1_SSID, TEST_PASS, false));
  TEST_ASSERT_TRUE_MESSAGE(millis() - started < 500, "already connected: returns at once");
}

void test_fast_connect_cache() {
  requireFs();
  requireTest1();
  uint8_t bssid[6];
  memcpy(bssid, WiFi.BSSID(), 6);
  const uint8_t channel = WiFi.channel();

  TEST_ASSERT_TRUE_MESSAGE(fastConnectCacheIsValid(channel, bssid), "router found on its channel");
  bssid[5] ^= 0xFF;
  TEST_ASSERT_FALSE_MESSAGE(fastConnectCacheIsValid(channel, bssid), "another BSSID");
  TEST_ASSERT_FALSE_MESSAGE(fastConnectCacheIsValid(0, bssid), "no channel");
  TEST_ASSERT_FALSE_MESSAGE(fastConnectCacheIsValid(channel, nullptr), "no BSSID");
}


// ---- Reconnect ----

void test_reconnect_with_saved_network() {
  requireFs();
  requireTest1(); // creds.txt with channel and BSSID
  disconnectStation();

  TEST_ASSERT_EQUAL(WL_CONNECTED, networkReconnect());
  TEST_ASSERT_TRUE(currentSsidEquals(TEST1_SSID));
}

void test_reconnect_without_saved_network() {
  requireFs();
  disconnectStation();
  LittleFS.remove(CREDS_FILE);

  const unsigned long started = millis();
  TEST_ASSERT_NOT_EQUAL(WL_CONNECTED, networkReconnect());
  TEST_ASSERT_TRUE_MESSAGE(millis() - started < 1000, "no creds.txt: no connection attempt");
}

void test_hidden_network() {
  requireFs();
  disconnectStation();
  TEST_ASSERT_EQUAL_MESSAGE(WL_CONNECTED, connectClockToNetwork(TEST2_SSID, TEST_PASS, true), "connect to hidden Test2");

  char buf[128];
  const char* data[5];
  TEST_ASSERT_TRUE(loadNetworkInfo(buf, sizeof(buf), data));
  TEST_ASSERT_EQUAL_STRING(TEST2_SSID, data[0]);
  TEST_ASSERT_EQUAL_STRING_MESSAGE("true", data[2], "saved as hidden");
}


// ---- NTP ----

void test_time_sync_over_ntp() {
  // updateTime() as the clock runs it: the saved connection, NTP, then the RTC
  requireRtc();
  requireTest1();
  constexpr uint32_t SECONDS_1900_TO_1970 = 2208988800UL;

  uint32_t secs_since_1900 = 0;
  TEST_ASSERT_TRUE_MESSAGE(readTimestamp(secs_since_1900), "NTP answer");
  const uint32_t utc = secs_since_1900 - SECONDS_1900_TO_1970;
  TEST_ASSERT_TRUE_MESSAGE(utc >= at(2026, 1, 1, 0, 0), "NTP time after 2026");

  rtc.adjust(DateTime(at(2020, 1, 1, 0, 0)));
  timezone_offset = 0;
  daylight_saving_enabled = false;
  connected_to_ntp = false;
  TEST_ASSERT_TRUE(updateTime());
  TEST_ASSERT_TRUE(connected_to_ntp);

  const uint32_t rtc_time = rtc.now().unixtime();
  TEST_ASSERT_TRUE_MESSAGE(rtc_time >= utc && rtc_time <= utc + 10, "RTC set to the NTP time (UTC, no DST)");
}


void setUp() {}
void tearDown() {}

void setup() {
  saveBoardState();
  startWifi();

  UNITY_BEGIN();
  RUN_TEST(test_parse_bssid);
  RUN_TEST(test_network_info_layouts);
  RUN_TEST(test_soft_ap_started);
  RUN_TEST(test_scan_finds_visible_networks_only);
  RUN_TEST(test_wrong_password_is_not_saved);
  RUN_TEST(test_connect_saves_network_info);
  RUN_TEST(test_fast_connect_cache);
  RUN_TEST(test_reconnect_with_saved_network);
  RUN_TEST(test_reconnect_without_saved_network);
  RUN_TEST(test_hidden_network);
  RUN_TEST(test_time_sync_over_ntp);

  disconnectStation();
  restoreBoardState();
  UNITY_END();
}

void loop() {}
