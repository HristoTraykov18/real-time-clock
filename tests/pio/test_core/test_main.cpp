// Tests of CoreUtils on the board: daylight saving, time updates, the timer and the settings read at start
#include "../board_test_helpers.h"
#include "CoreUtils.h"


// ---- Daylight saving (EU rules as the firmware applies them) ----

void test_last_sunday_date() {
  const struct { uint16_t year; uint8_t month; uint8_t sunday; } months[] = {
    {2026, 3, 29}, {2026, 10, 25}, {2027, 3, 28}, {2027, 10, 31}, {2028, 3, 26}, {2028, 10, 29}};
  const uint8_t days[] = {1, 10, 20, 31}; // Any day of the month gives that month's last Sunday

  for (const auto& m : months) {
    for (uint8_t day : days) {
      DateTime date(m.year, m.month, day, 12, 0, 0);
      char what[48];
      snprintf(what, sizeof(what), "last Sunday of %u-%02u from day %u", m.year, m.month, day);
      TEST_ASSERT_EQUAL_UINT8_MESSAGE(m.sunday, getLastSundayDate(date), what);
    }
  }
}

void test_daylight_saving_period() {
  // Local standard time. March: active from 3:00 on the last Sunday; October: active before 2:00 on the last Sunday
  const struct { uint32_t time; bool active; const char* what; } cases[] = {
    {at(2026, 1, 15, 12, 0), false, "January"},
    {at(2026, 3, 1, 12, 0), false, "early March"},
    {at(2026, 3, 28, 23, 0), false, "day before the March change"},
    {at(2026, 3, 29, 2, 59), false, "March change day, 2:59"},
    {at(2026, 3, 29, 3, 0), true, "March change day, 3:00"},
    {at(2026, 3, 30, 0, 0), true, "day after the March change"},
    {at(2026, 4, 1, 0, 0), true, "April"},
    {at(2026, 7, 1, 12, 0), true, "July"},
    {at(2026, 9, 30, 23, 59), true, "end of September"},
    {at(2026, 10, 1, 0, 0), true, "early October"},
    {at(2026, 10, 24, 23, 59), true, "day before the October change"},
    {at(2026, 10, 25, 1, 59), true, "October change day, 1:59"},
    {at(2026, 10, 25, 2, 0), false, "October change day, 2:00"},
    {at(2026, 10, 26, 0, 0), false, "day after the October change"},
    {at(2026, 11, 1, 0, 0), false, "November"},
    {at(2026, 12, 31, 23, 59), false, "end of December"},
    {at(2027, 3, 28, 2, 59), false, "2027 March change day, 2:59"},
    {at(2027, 3, 28, 3, 0), true, "2027 March change day, 3:00"},
    {at(2027, 10, 31, 1, 59), true, "2027 October change day (the 31st), 1:59"},
    {at(2027, 10, 31, 2, 0), false, "2027 October change day (the 31st), 2:00"},
  };

  for (const auto& c : cases)
    TEST_ASSERT_EQUAL_MESSAGE(c.active, isDaylightSavingPeriod((time_t)c.time), c.what);
}


// ---- Time updates with a timezone offset (applyTimeUpdate, as updateTimeFromNTP calls it) ----

void test_time_update_with_timezone_and_daylight_saving() {
  requireRtc();
  const struct { uint32_t utc; int8_t timezone; bool dst_enabled; uint32_t shown; bool dst_active; const char* what; } cases[] = {
    {at(2026, 7, 1, 9, 0), 2, true, at(2026, 7, 1, 12, 0), true, "summer, UTC+2, DST on: 12:00"},
    {at(2026, 1, 15, 9, 0), 2, true, at(2026, 1, 15, 11, 0), false, "winter, UTC+2: 11:00"},
    {at(2026, 7, 1, 9, 0), 2, false, at(2026, 7, 1, 11, 0), false, "summer, UTC+2, DST off: 11:00"},
    {at(2026, 1, 15, 3, 0), -5, true, at(2026, 1, 14, 22, 0), false, "winter, UTC-5: previous day 22:00"},
    {at(2026, 3, 29, 0, 59), 2, true, at(2026, 3, 29, 2, 59), false, "March change day before 3:00"},
    {at(2026, 3, 29, 1, 0), 2, true, at(2026, 3, 29, 4, 0), true, "March change day at 3:00: shown as 4:00"},
  };

  for (const auto& c : cases) {
    daylight_saving_enabled = c.dst_enabled;
    timezone_offset = c.timezone;
    applyTimeUpdate((time_t)c.utc + timezone_offset * 3600L);
    assertRtcTime(c.shown, c.what);
    TEST_ASSERT_EQUAL_MESSAGE(c.dst_active, daylight_saving_active, c.what);
  }
}

void test_daylight_saving_change_on_the_rtc() {
  requireRtc();
  daylight_saving_enabled = true;

  daylight_saving_active = false;
  rtc.adjust(DateTime(at(2026, 3, 29, 3, 0, 5)));
  daylightSavingChange();
  assertRtcTime(at(2026, 3, 29, 4, 0, 5), "March change: one hour forward");
  TEST_ASSERT_TRUE(daylight_saving_active);

  daylight_saving_active = true;
  rtc.adjust(DateTime(at(2026, 10, 25, 3, 0, 5)));
  daylightSavingChange();
  assertRtcTime(at(2026, 10, 25, 2, 0, 5), "October change: one hour back");
  TEST_ASSERT_FALSE(daylight_saving_active);

  daylight_saving_active = true;
  rtc.adjust(DateTime(at(2026, 7, 1, 12, 0, 5)));
  daylightSavingChange();
  assertRtcTime(at(2026, 7, 1, 12, 0, 5), "July with DST already active: unchanged");
}


// ---- Timer ----

void test_timer_countdown() {
  timer_status = 1;
  timer_duration = 3;
  timer_millis = millis() - 1000;
  timerCountdown();
  TEST_ASSERT_EQUAL_INT32_MESSAGE(2, timer_duration, "one second passed: one second less");

  timerCountdown();
  TEST_ASSERT_EQUAL_INT32_MESSAGE(2, timer_duration, "less than a second since: unchanged");

  timer_millis = millis() - 2000; // The loop was late: the next call catches up one second at a time
  timerCountdown();
  timerCountdown();
  TEST_ASSERT_EQUAL_INT32(0, timer_duration);
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(1, timer_status, "still running at zero");

  timer_millis = millis() - 1000;
  timerCountdown();
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(0, timer_status, "stops one second after reaching zero");

  timer_duration = 5;
  timer_millis = millis() - 5000;
  timerCountdown();
  TEST_ASSERT_EQUAL_INT32_MESSAGE(5, timer_duration, "paused: no countdown");
}


// ---- Settings read at start ----

void test_settings_read_at_start() {
  requireFs();
  writeFile(SETTINGS_FILE,
    "<espSettings><daylightSavingEnabled>false</daylightSavingEnabled><timeSyncMode>wifi</timeSyncMode>"
    "<autoBrightnessControl>false</autoBrightnessControl><manualBrightnessLevel>1</manualBrightnessLevel>"
    "<timezoneHoursOffset>-3</timezoneHoursOffset><workMode>timer</workMode><timerDuration>359999</timerDuration>"
    "</espSettings>");
  daylight_saving_enabled = true;
  auto_brightness = true;
  display_brightness = last_display_brightness = 99;
  timezone_offset = 0;
  work_mode_is_timer = false;
  timer_duration = 0;

  getInitialClockSettings();

  TEST_ASSERT_FALSE(daylight_saving_enabled);
  TEST_ASSERT_FALSE(auto_brightness);
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(LIGHT_LEVELS[1][1], display_brightness, "manual level 1");
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(LIGHT_LEVELS[1][1], last_display_brightness, "manual level 1 kept for auto off");
  TEST_ASSERT_EQUAL_INT8(-3, timezone_offset);
  TEST_ASSERT_TRUE(work_mode_is_timer);
  TEST_ASSERT_EQUAL_INT32(359999, timer_duration);
}

void test_settings_invalid_or_missing_values_keep_defaults() {
  requireFs();
  writeFile(SETTINGS_FILE, "<espSettings><autoBrightnessControl>false</autoBrightnessControl>"
                           "<manualBrightnessLevel>9</manualBrightnessLevel></espSettings>");
  display_brightness = 99;
  getInitialClockSettings();
  TEST_ASSERT_EQUAL_UINT8_MESSAGE(99, display_brightness, "an invalid manual level keeps the brightness");

  writeFile(SETTINGS_FILE, "<espSettings><timezoneHoursOffset>5</timezoneHoursOffset></espSettings>");
  daylight_saving_enabled = true;
  work_mode_is_timer = false;
  timer_duration = 42;
  getInitialClockSettings();
  TEST_ASSERT_EQUAL_INT8(5, timezone_offset);
  TEST_ASSERT_TRUE_MESSAGE(daylight_saving_enabled && !work_mode_is_timer && timer_duration == 42,
                           "values without a tag stay as they were");
}


void setUp() {}
void tearDown() {}

void setup() {
  saveBoardState();

  UNITY_BEGIN();
  RUN_TEST(test_last_sunday_date);
  RUN_TEST(test_daylight_saving_period);
  RUN_TEST(test_time_update_with_timezone_and_daylight_saving);
  RUN_TEST(test_daylight_saving_change_on_the_rtc);
  RUN_TEST(test_timer_countdown);
  RUN_TEST(test_settings_read_at_start);
  RUN_TEST(test_settings_invalid_or_missing_values_keep_defaults);

  restoreBoardState();
  UNITY_END();
}

void loop() {}
