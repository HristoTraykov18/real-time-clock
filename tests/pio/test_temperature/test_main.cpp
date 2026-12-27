// Tests of the Temperature module on the board: the DS18B20 answers with a plausible reading, and the display
// shows the time for 7 seconds, then the temperature for 4
#include "../board_test_helpers.h"
#include "TemperatureModule.h"


void test_sensor_found_and_reading_in_range() {
  temperatureSensor.begin();
  DeviceAddress address;
  TEST_ASSERT_TRUE_MESSAGE(temperatureSensor.getAddress(address, 0), "DS18B20 not found on the 1-Wire bus");

  temperatureSensor.requestTemperatures();
  const float reading = temperatureSensor.getTempC(address, 2);
  char what[48];
  snprintf(what, sizeof(what), "reading %.1f C, shown range -79 to 99", (double)reading);
  TEST_ASSERT_TRUE_MESSAGE(reading >= -79.0f && reading <= 99.0f, what);
}

void test_time_and_temperature_cycle() {
  // printCurrentTemperature() marks the second as shown, printCurrentTime() does not
  requireRtc();
  initializeTemperatureSensor();

  for (uint8_t step = 1; step <= 12; step++) {
    second_now = (int8_t)step;
    last_second = -1;
    printCurrentTimeOrTemperature();

    const bool temperature_shown = step >= 8 && step <= 11;
    char what[40];
    snprintf(what, sizeof(what), "second %u: %s expected", step, temperature_shown ? "temperature" : "time");
    TEST_ASSERT_EQUAL_INT8_MESSAGE(temperature_shown ? step : -1, last_second, what);
  }
}


void setUp() {}
void tearDown() {}

void setup() {
  saveBoardState();

  UNITY_BEGIN();
  RUN_TEST(test_sensor_found_and_reading_in_range);
  RUN_TEST(test_time_and_temperature_cycle);

  restoreBoardState();
  UNITY_END();
}

void loop() {}
