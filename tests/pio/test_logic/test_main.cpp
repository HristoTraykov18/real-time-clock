// Tests of the clock logic on the board (Unity on the chip, real libraries): daylight saving, time updates with a
// timezone offset, the timer countdown, and reading and writing the settings file. They change the board's RTC time
// and settings file while they run and put both back at the end.
#include <Arduino.h>
#include <unity.h>

#include "Globals.h"
#include "ConfigUtils.h"
#include "CoreUtils.h"
#include "EspUtils.h"

static bool rtc_ready = false;
static bool fs_ready = false;

// Put back at the end
static uint32_t saved_rtc_time = 0;
static unsigned long saved_at_ms = 0;
static String saved_settings;
static bool settings_existed = false;

static const char* const TEST_SETTINGS =
  "<?xml version=\"1.0\" encoding=\"UTF-8\" ?>\n"
  "<espSettings>\n"
  "    <daylightSavingEnabled>true</daylightSavingEnabled>\n"
  "    <timeSyncMode>wifi</timeSyncMode>\n"
  "    <autoBrightnessControl>true</autoBrightnessControl>\n"
  "    <manualBrightnessLevel>3</manualBrightnessLevel>\n"
  "    <timezoneHoursOffset>0</timezoneHoursOffset>\n"
  "    <workMode>rtc</workMode>\n"
  "    <timerDuration>3600</timerDuration>\n"
  "</espSettings>";

static uint32_t at(uint16_t year, uint8_t month, uint8_t day, uint8_t hour, uint8_t minute, uint8_t second = 0) {
  return DateTime(year, month, day, hour, minute, second).unixtime();
}

static void writeSettings(const char* text) {
  File f = LittleFS.open(SETTINGS_FILE, "w");
  f.print(text);
  f.close();
}

static String readSettings() {
  File f = LittleFS.open(SETTINGS_FILE, "r");
  String text = f ? f.readString() : String();
  f.close();
  return text;
}

// The RTC time read back right after setting it: the RTC keeps counting, so allow 2 seconds
static void assertRtcTime(uint32_t expected, const char* what) {
  const uint32_t now = rtc.now().unixtime();
  TEST_ASSERT_TRUE_MESSAGE(now >= expected && now <= expected + 2, what);
}

static void requireRtc() { TEST_ASSERT_TRUE_MESSAGE(rtc_ready, "RTC (DS3231) not found on the I2C bus"); }
static void requireFs() { TEST_ASSERT_TRUE_MESSAGE(fs_ready, "The file system could not be mounted"); }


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

  daylight_saving_enabled = false;
  daylightSavingChange();
  assertRtcTime(at(2026, 7, 1, 11, 0, 5), "DST switched off in July: one hour back");
  TEST_ASSERT_FALSE(daylight_saving_active);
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


// ---- Settings file ----

void test_settings_read_at_start() {
  requireFs();
  writeSettings(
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
  const char* const invalid_levels[] = {"9", "12", ""};

  for (const char* level : invalid_levels) {
    char text[160];
    snprintf(text, sizeof(text), "<espSettings><autoBrightnessControl>false</autoBrightnessControl>"
                                 "<manualBrightnessLevel>%s</manualBrightnessLevel></espSettings>", level);
    writeSettings(text);
    display_brightness = 99;
    getInitialClockSettings();
    TEST_ASSERT_EQUAL_UINT8_MESSAGE(99, display_brightness, "an invalid manual level keeps the brightness");
  }

  writeSettings("<espSettings><timezoneHoursOffset>5</timezoneHoursOffset></espSettings>");
  daylight_saving_enabled = true;
  work_mode_is_timer = false;
  timer_duration = 42;
  getInitialClockSettings();
  TEST_ASSERT_EQUAL_INT8(5, timezone_offset);
  TEST_ASSERT_TRUE_MESSAGE(daylight_saving_enabled && !work_mode_is_timer && timer_duration == 42,
                           "values without a tag stay as they were");
}

void test_settings_file_edit_changes_one_value() {
  requireFs();
  writeSettings(TEST_SETTINGS);
  editSettingsFile("7", SettingId::TimezoneOffset);
  String expected = TEST_SETTINGS;
  expected.replace("<timezoneHoursOffset>0<", "<timezoneHoursOffset>7<");
  TEST_ASSERT_EQUAL_STRING(expected.c_str(), readSettings().c_str());

  editSettingsFile("7", SettingId::TimezoneOffset); // Same value: the file stays the same
  TEST_ASSERT_EQUAL_STRING(expected.c_str(), readSettings().c_str());
}

void test_settings_edit_functions() {
  requireFs();
  writeSettings(TEST_SETTINGS);
  timezone_offset = 0;
  work_mode_is_timer = false;
  auto_brightness = true;

  editTimezoneOffset("-5");
  TEST_ASSERT_EQUAL_INT8(-5, timezone_offset);
  TEST_ASSERT_TRUE(readSettings().indexOf("<timezoneHoursOffset>-5</timezoneHoursOffset>") >= 0);

  editWorkMode("timer");
  TEST_ASSERT_TRUE(work_mode_is_timer);
  TEST_ASSERT_TRUE(readSettings().indexOf("<workMode>timer</workMode>") >= 0);
  editWorkMode("rtc");
  TEST_ASSERT_FALSE(work_mode_is_timer);

  editAutoBrightness("false");
  TEST_ASSERT_FALSE(auto_brightness);
  TEST_ASSERT_TRUE(readSettings().indexOf("<autoBrightnessControl>false</autoBrightnessControl>") >= 0);

  TEST_ASSERT_TRUE(editManualBrightness("2"));
  TEST_ASSERT_EQUAL_UINT8(LIGHT_LEVELS[2][1], display_brightness);
  TEST_ASSERT_TRUE(readSettings().indexOf("<manualBrightnessLevel>2</manualBrightnessLevel>") >= 0);
  const String before = readSettings();
  TEST_ASSERT_FALSE_MESSAGE(editManualBrightness("9"), "level 9 is rejected");
  TEST_ASSERT_EQUAL_STRING_MESSAGE(before.c_str(), readSettings().c_str(), "a rejected level changes nothing");

  timer_status = 0;
  editTimerDuration("90");
  TEST_ASSERT_TRUE(timer_status == 1 && timer_duration == 90);
  TEST_ASSERT_TRUE(readSettings().indexOf("<timerDuration>90</timerDuration>") >= 0);
}

void test_daylight_saving_switch_from_the_settings() {
  requireFs();
  requireRtc();
  writeSettings(TEST_SETTINGS);
  daylight_saving_enabled = true;
  daylight_saving_active = true;
  rtc.adjust(DateTime(at(2026, 7, 1, 12, 0, 5)));

  editDaylightSavingEnabled("false");
  TEST_ASSERT_FALSE(daylight_saving_enabled);
  TEST_ASSERT_TRUE(readSettings().indexOf("<daylightSavingEnabled>false</daylightSavingEnabled>") >= 0);
  assertRtcTime(at(2026, 7, 1, 11, 0, 5), "switched off in July: one hour back");
}

void test_light_level_index() {
  for (uint8_t level = 0; level < LIGHT_LEVELS_COUNT; level++) {
    const char value[2] = {(char)('0' + level), '\0'};
    TEST_ASSERT_EQUAL_INT8(level, lightLevelIndex(value));
  }

  const char too_high[2] = {(char)('0' + LIGHT_LEVELS_COUNT), '\0'};
  const char* const invalid[] = {too_high, "", "12", "a", "-1", " 1"};

  for (const char* value : invalid)
    TEST_ASSERT_EQUAL_INT8_MESSAGE(-1, lightLevelIndex(value), value);
}


void setUp() {}
void tearDown() {}

void setup() {
  delay(2000); // Time for the serial connection after the reset

  rtc_ready = rtc.begin();
  fs_ready = espFsBegin();

  if (rtc_ready) {
    saved_rtc_time = rtc.now().unixtime();
    saved_at_ms = millis();
  }

  if (fs_ready) {
    settings_existed = LittleFS.exists(SETTINGS_FILE);
    saved_settings = readSettings();
  }

  UNITY_BEGIN();
  RUN_TEST(test_last_sunday_date);
  RUN_TEST(test_daylight_saving_period);
  RUN_TEST(test_time_update_with_timezone_and_daylight_saving);
  RUN_TEST(test_daylight_saving_change_on_the_rtc);
  RUN_TEST(test_timer_countdown);
  RUN_TEST(test_settings_read_at_start);
  RUN_TEST(test_settings_invalid_or_missing_values_keep_defaults);
  RUN_TEST(test_settings_file_edit_changes_one_value);
  RUN_TEST(test_settings_edit_functions);
  RUN_TEST(test_daylight_saving_switch_from_the_settings);
  RUN_TEST(test_light_level_index);

  // Put the RTC time and the settings file back (also after a failed test)
  if (rtc_ready)
    rtc.adjust(DateTime(saved_rtc_time + (millis() - saved_at_ms) / 1000));

  if (fs_ready) {
    if (settings_existed)
      writeSettings(saved_settings.c_str());
    else
      LittleFS.remove(SETTINGS_FILE);
  }

  UNITY_END();
}

void loop() {}
