// Tests of DisplayUtils on the board: the connect blink, Conn and the display update. The TM1637 cannot be read
// back, so the tests check the brightness and state the functions leave
#include "../board_test_helpers.h"
#include "DisplayUtils.h"

static const uint8_t LEVEL = LIGHT_LEVELS[1][1]; // Neither 0 nor the brightest level
static const uint8_t MAX_LEVEL = LIGHT_LEVELS[LIGHT_LEVELS_COUNT - 1][1];

// A device just connected to the clock's network, brightness at LEVEL under automatic control
static void startBlink(bool time_synced) {
  connected_to_ntp = time_synced;
  auto_brightness = true;
  display_brightness = LEVEL;
  blink_count = 0;
  display_client_connected = true;
}


void test_connect_blink() {
  // 6 steps alternating with LEVEL: off first before a time sync, brightest first after one
  for (bool time_synced : {false, true}) {
    startBlink(time_synced);
    const char* what = time_synced ? "after a time sync" : "before a time sync";

    for (uint8_t step = 0; step < 6; step++) {
      flashDisplay();
      const uint8_t expected = step % 2 == 0 ? (time_synced ? MAX_LEVEL : 0) : LEVEL;
      TEST_ASSERT_EQUAL_UINT8_MESSAGE(expected, display_brightness, what);

      if (step == 0)
        TEST_ASSERT_FALSE_MESSAGE(auto_brightness, "automatic brightness paused while blinking");
    }

    TEST_ASSERT_EQUAL_INT8_MESSAGE(0, blink_count, what);
    TEST_ASSERT_FALSE_MESSAGE(display_client_connected, what);
    TEST_ASSERT_TRUE_MESSAGE(auto_brightness, "automatic brightness back after the blink");

    flashDisplay();
    TEST_ASSERT_EQUAL_UINT8_MESSAGE(LEVEL, display_brightness, "no blink without a new connection");
  }
}

void test_conn() {
  // During a blink, Conn ends it and restores the brightness and automatic control
  startBlink(false);
  flashDisplay(); // First blink step: display off
  TEST_ASSERT_EQUAL_UINT8(0, display_brightness);

  showConnecting();
  TEST_ASSERT_EQUAL_INT8(0, blink_count);
  TEST_ASSERT_FALSE(display_client_connected);
  TEST_ASSERT_TRUE_MESSAGE(auto_brightness, "automatic brightness restored");
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(LEVEL, display_brightness, "brightness restored");

  // Without a blink, Conn changes nothing
  auto_brightness = false;
  showConnecting();
  TEST_ASSERT_FALSE_MESSAGE(auto_brightness, "no blink: automatic brightness unchanged");
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(LEVEL, display_brightness, "no blink: brightness unchanged");
}

void test_display_update_in_both_modes() {
  // One display update per second: timer mode shows the remaining time, RTC mode the time (or the temperature)
  requireRtc();
  display_client_connected = false;
  blink_count = 0;

  work_mode_is_timer = true;
  timer_status = 0;
  timer_duration = 3725;
  second_now = 17;
  last_second = -1;
  visualizeOnDisplay();
  TEST_ASSERT_EQUAL_INT8_MESSAGE(17, last_second, "timer mode: second marked as shown");
  TEST_ASSERT_EQUAL_INT32_MESSAGE(3725, timer_duration, "showing the timer does not count it down");

  work_mode_is_timer = false;
  second_now = 18;
  visualizeOnDisplay();
  TEST_ASSERT_EQUAL_INT8_MESSAGE(18, last_second, "RTC mode: second marked as shown");
}


void setUp() {}
void tearDown() {}

void setup() {
  saveBoardState();

  UNITY_BEGIN();
  RUN_TEST(test_connect_blink);
  RUN_TEST(test_conn);
  RUN_TEST(test_display_update_in_both_modes);

  restoreBoardState();
  UNITY_END();
}

void loop() {}
