// Tests of NetworkUtils.cpp and DisplayUtils.cpp on the PC: the background reconnect rules, "Conn" on the display
// and reading creds.txt. Time, Wi-Fi and the display are simulated by tests/native/mocks.
#include <unity.h>
#include "NetworkUtils.cpp"
#include "DisplayUtils.cpp"

// Definitions of the globals the mocks declare
unsigned long mock_millis = 0;
MockSerial Serial; MockFS LittleFS; MockRtc rtc; MockWiFi WiFi; MockUdp udp; MockServer softwareUpdateServer; MockTm1637 tm1637;
std::map<std::string, std::string> mock_files;
bool mock_router_visible = false; int mock_scans = 0; int mock_time_syncs = 0;

// Scheduled events: a phone associating at a given time
static long phone_at = -1;
void mock_advance(unsigned long ms) {
  for (unsigned long i = 0; i < ms; i++) {
    mock_millis++;
    if (phone_at >= 0 && (long)mock_millis >= phone_at) { ap_station_associated = true; phone_at = -1; }
    if (WiFi.pending && mock_millis >= WiFi.connect_due) { WiFi.pending = false; WiFi.st = WL_CONNECTED; }
  }
}

#define CHECK(cond, what) TEST_ASSERT_TRUE_MESSAGE(cond, what)

static const uint8_t CONN[4] = {0x39, 0x5C, 0x54, 0x54};
static bool displayShowsConn() { return tm1637.last_segments == std::vector<uint8_t>(CONN, CONN + 4); }

static void reset(bool creds = true, bool router = false, long connect_after = -1) {
  mock_millis = 100000; phone_at = -1; ap_station_associated = false; radio_settle_until_ms = 0;
  mock_files.clear();
  if (creds) mock_files[CREDS_FILE] = "Home\nsecret123\nfalse\n6\n01:02:03:04:05:06";
  mock_router_visible = router; mock_scans = 0;
  WiFi = MockWiFi(); WiFi.connect_after_ms = connect_after;
  tm1637 = MockTm1637(); blink_count = 0; display_client_connected = false;
  display_brightness = last_display_brightness = DEFAULT_BRIGHTNESS; auto_brightness = true;
}


// 1. Background, router seen, connect never succeeds; a phone associates 2 s into the fast connect
void test_background_stops_when_a_phone_associates_during_connect() {
  wl_status_t st;
  unsigned long t0;
  reset(true, true, -1);
  phone_at = 100000 + 150 + 2000; // after the first scan (150 ms) + 2 s
  t0 = mock_millis;
  st = networkReconnect();
  CHECK(st != WL_CONNECTED, "1: not connected");
  CHECK(mock_millis - t0 <= 150 + 2000 + 10, "1: stops within 10 ms of the phone associating");
  CHECK(WiFi.disconnects == 1, "1: WiFi.disconnect() stops the attempt");
  CHECK(WiFi.begins == 1, "1: full-connect fallback skipped");
  CHECK(tm1637.segment_writes == 0, "1: no Conn for a background attempt");
}

// 2. Background, router not seen: the phone associates during the single-channel scans (150 ms scan + 500 ms pause)
void test_background_stops_between_scans() {
  unsigned long t0;
  reset(true, false, -1);
  phone_at = 100000 + 1000;
  t0 = mock_millis;
  networkReconnect();
  CHECK(mock_millis - t0 <= 1000 + 650, "2: stops before the next scan");
  CHECK(mock_scans == 2, "2: two scans, no third");
  CHECK(WiFi.begins == 0, "2: no connect attempt after the phone associated");
}

// 3. Background, phone already associated: nothing is tried
void test_background_skipped_while_a_phone_is_associated() {
  reset(true, true, -1); ap_station_associated = true;
  networkReconnect();
  CHECK(mock_scans == 0 && WiFi.begins == 0, "3: no scan, no connect");
}

// 4. Background, no phone, router connects after 3 s: connected as before
void test_background_connects_without_a_phone() {
  wl_status_t st;
  reset(true, true, 3000);
  st = networkReconnect();
  CHECK(st == WL_CONNECTED, "4: connects");
  CHECK(WiFi.disconnects == 0, "4: no disconnect");
}

// 5. Web UI request, phone associated, router never connects: runs to the end and shows Conn
void test_web_ui_request_runs_to_the_end_with_conn() {
  wl_status_t st;
  unsigned long t0;
  reset(true, true, -1); ap_station_associated = true;
  t0 = mock_millis;
  st = networkReconnect(true);
  CHECK(st != WL_CONNECTED, "5: not connected");
  CHECK(WiFi.begins == 2, "5: fast connect and full connect both ran");
  CHECK(mock_millis - t0 >= 7500 + 18000, "5: not stopped by the associated phone");
  CHECK(WiFi.disconnects == 0, "5: no disconnect");
  CHECK(displayShowsConn(), "5: Conn shown");
}

// 6. Web UI request when already connected: no attempt, no Conn
void test_web_ui_request_when_connected_does_nothing() {
  wl_status_t st;
  reset(true, true, -1); WiFi.st = WL_CONNECTED;
  st = networkReconnect(true);
  CHECK(st == WL_CONNECTED && WiFi.begins == 0 && tm1637.segment_writes == 0, "6: connected, nothing done, no Conn");
}

// 7. Web UI request without a saved network: no Conn
void test_web_ui_request_without_saved_network_shows_no_conn() {
  reset(false);
  networkReconnect(true);
  CHECK(WiFi.begins == 0 && tm1637.segment_writes == 0, "7: no saved network, no Conn");
}

// 8. Conn during a connect blink: blink ended, normal brightness restored before the text
void test_conn_ends_a_running_blink() {
  reset(true, false, -1); ap_station_associated = true;
  blink_count = 3; display_client_connected = true; auto_brightness = false; last_display_brightness = 4; display_brightness = 0;
  networkReconnect(true);
  CHECK(blink_count == 0 && !display_client_connected, "8: blink ended");
  CHECK(tm1637.brightness == 4 && display_brightness == 4, "8: normal brightness restored");
  CHECK(displayShowsConn(), "8: Conn shown");
}

// 9. manageStaReconnect: one attempt after boot (retry_count starts at 2); a stopped attempt does not count
void test_manage_sta_reconnect_retries_and_back_off() {
  reset(true, false, -1); rtc.t = 10 * 3600;
  phone_at = 100000 + 300;   // phone associates during the first scan pause
  manageStaReconnect();
  CHECK(mock_scans >= 1 && WiFi.begins == 0, "9: attempt started and stopped for the phone");
  ap_station_associated = false; radio_settle_until_ms = 0; // phone left, settle passed
  int scans_before = mock_scans;
  manageStaReconnect();      // still allowed: the stopped attempt was not counted
  CHECK(mock_scans > scans_before && WiFi.begins == 1, "9: boot attempt runs (fast scans + full connect)");
  scans_before = mock_scans; int begins_before = WiFi.begins;
  manageStaReconnect();      // that attempt failed: back-off for this hour
  CHECK(mock_scans == scans_before && WiFi.begins == begins_before, "9: back-off, no attempt in the same hour");
  ap_station_associated = true;
  rtc.t += 3600;             // next hour, but a phone is associated: skipped
  manageStaReconnect();
  CHECK(mock_scans == scans_before, "9: skipped while a phone is associated");
  ap_station_associated = false;
  manageStaReconnect();      // back-off ends at the hour change: retry_count 0 -> attempts again
  manageStaReconnect();
  CHECK(mock_scans > scans_before, "9: attempts again after the hour changed");
  CHECK(mock_time_syncs == 0, "9: manageStaReconnect does not sync the time");
}

// 10. manageStaReconnect skips during the radio-settle window
void test_manage_sta_reconnect_waits_for_radio_settle() {
  reset(true, false, -1); radio_settle_until_ms = mock_millis + 5000; rtc.t += 7200;
  manageStaReconnect();
  CHECK(mock_scans == 0, "10: skipped during radio settle");
}

// 11. creds.txt from rtc_setup (SSID, password, hidden flag; no channel, no BSSID) as the firmware reads it
void test_creds_written_by_rtc_setup() {
  // The exact bytes rtc_setup writes ("Include Network Info"); tests/setup checks rtc_setup against the same layout
  const std::string layouts[2][3] = {{"Home Wi-Fi\nsecret123\nfalse", "Home Wi-Fi", "secret123"},
                                     {"\xD0\x94\xD0\xBE\xD0\xBC\n\nfalse", "\xD0\x94\xD0\xBE\xD0\xBC", ""}}; // "Дом", open network
  wl_status_t st;

  for (const auto& layout : layouts) {
    const std::string& creds = layout[0];
    const std::string& ssid = layout[1];
    const std::string& pass = layout[2];

    reset(false, true, 3000); mock_files[CREDS_FILE] = creds;
    char buf[128]; const char* data[5];
    CHECK(loadNetworkInfo(buf, sizeof(buf), data), "11: loadNetworkInfo reads it");
    CHECK(data[0] && ssid == data[0] && data[1] && pass == data[1] && data[2] && strcmp(data[2], "false") == 0, "11: SSID, password, hidden flag");
    CHECK(!data[3] && !data[4], "11: no channel and no BSSID fields");
    initializeSoftAP();
    CHECK(WiFi.softap_channel == 1, "11: softAP falls back to channel 1");
    st = networkReconnect();
    CHECK(mock_scans == 0 && WiFi.begins == 1 && WiFi.begin_channel == 0 && !WiFi.begin_with_bssid, "11: full connect only (no fast-connect scan)");
    CHECK(WiFi.begin_ssid == ssid && WiFi.begin_pass == pass, "11: connects with the SSID and password from the file");
    CHECK(st == WL_CONNECTED, "11: connected");
    CHECK(mock_files[CREDS_FILE] == ssid + "\n" + pass + "\nfalse\n6\n01:02:03:04:05:06", "11: clock rewrites creds.txt with channel and BSSID after connecting");

    // Why rtc_setup writes no line break at the end: the firmware would read an empty channel (softAP channel 0)
    reset(false); mock_files[CREDS_FILE] = creds + "\n";
    initializeSoftAP();
    CHECK(WiFi.softap_channel == 0, "11: (a trailing line break would give softAP channel 0)");
  }
}

void setUp() {}
void tearDown() {}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_background_stops_when_a_phone_associates_during_connect);
  RUN_TEST(test_background_stops_between_scans);
  RUN_TEST(test_background_skipped_while_a_phone_is_associated);
  RUN_TEST(test_background_connects_without_a_phone);
  RUN_TEST(test_web_ui_request_runs_to_the_end_with_conn);
  RUN_TEST(test_web_ui_request_when_connected_does_nothing);
  RUN_TEST(test_web_ui_request_without_saved_network_shows_no_conn);
  RUN_TEST(test_conn_ends_a_running_blink);
  RUN_TEST(test_manage_sta_reconnect_retries_and_back_off);
  RUN_TEST(test_manage_sta_reconnect_waits_for_radio_settle);
  RUN_TEST(test_creds_written_by_rtc_setup);
  return UNITY_END();
}
