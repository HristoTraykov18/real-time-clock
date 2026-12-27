// Tests of the Brightness module on the board: automatic brightness picks a light level and stays off while
// disabled or blinking. The light sensor value itself is not checked
#include "../board_test_helpers.h"
#include "BrightnessModule.h"

constexpr uint8_t BRIGHTNESS_CHANGE_ATTEMPTS = 3; // As in BrightnessModule.cpp

static bool isLightLevel(uint8_t brightness) {
  for (uint8_t i = 0; i < LIGHT_LEVELS_COUNT; i++) {
    if (LIGHT_LEVELS[i][1] == brightness)
      return true;
  }

  return false;
}


void test_auto_brightness_sets_a_light_level() {
  // Runs first: autoSetBrightness() keeps its attempt counter between calls
  auto_brightness = true;
  blink_count = 0;
  display_brightness = 99; // Not a light level, so the sensor's level always differs

  for (uint8_t i = 0; i < BRIGHTNESS_CHANGE_ATTEMPTS; i++)
    autoSetBrightness();

  char what[64];
  snprintf(what, sizeof(what), "brightness %u after %u readings", display_brightness, BRIGHTNESS_CHANGE_ATTEMPTS);
  TEST_ASSERT_TRUE_MESSAGE(isLightLevel(display_brightness), what);
}

void test_pause_keeps_brightness_then_changes_at_once() {
  // While automatic brightness is off or a blink runs, nothing changes; the first reading after it sets the level
  for (bool blink : {false, true}) {
    const char* pause = blink ? "connect blink" : "automatic brightness off";
    auto_brightness = !blink;
    blink_count = blink ? 3 : 0;
    display_brightness = 99;

    for (uint8_t i = 0; i < 5; i++)
      autoSetBrightness();

    TEST_ASSERT_EQUAL_UINT8_MESSAGE(99, display_brightness, pause);

    auto_brightness = true;
    blink_count = 0;
    autoSetBrightness();
    TEST_ASSERT_TRUE_MESSAGE(isLightLevel(display_brightness), pause);
  }
}


void setUp() {}
void tearDown() {}

void setup() {
  delay(2000); // Time for the serial connection after the reset

  UNITY_BEGIN();
  RUN_TEST(test_auto_brightness_sets_a_light_level);
  RUN_TEST(test_pause_keeps_brightness_then_changes_at_once);
  UNITY_END();
}

void loop() {}
