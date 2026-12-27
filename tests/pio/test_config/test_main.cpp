// Tests of ConfigUtils on the board: editing the settings file and the edit* functions
#include "../board_test_helpers.h"
#include "ConfigUtils.h"
#include "CoreUtils.h"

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

static bool settingsContain(const char* text) { return readFile(SETTINGS_FILE).indexOf(text) >= 0; }


void test_settings_file_edit_changes_one_value() {
  requireFs();
  writeFile(SETTINGS_FILE, TEST_SETTINGS);
  editSettingsFile("7", SettingId::TimezoneOffset);
  String expected = TEST_SETTINGS;
  expected.replace("<timezoneHoursOffset>0<", "<timezoneHoursOffset>7<");
  TEST_ASSERT_EQUAL_STRING(expected.c_str(), readFile(SETTINGS_FILE).c_str());

  editSettingsFile("7", SettingId::TimezoneOffset); // Same value: the file stays the same
  TEST_ASSERT_EQUAL_STRING(expected.c_str(), readFile(SETTINGS_FILE).c_str());
}

void test_settings_file_edit_without_file_or_tag() {
  requireFs();
  LittleFS.remove(SETTINGS_FILE);
  editSettingsFile("7", SettingId::TimezoneOffset);
  TEST_ASSERT_FALSE_MESSAGE(LittleFS.exists(SETTINGS_FILE), "no settings file: none is created");

  writeFile(SETTINGS_FILE, "<espSettings><workMode>rtc</workMode></espSettings>");
  editSettingsFile("7", SettingId::TimezoneOffset);
  TEST_ASSERT_EQUAL_STRING_MESSAGE("<espSettings><workMode>rtc</workMode></espSettings>",
                                   readFile(SETTINGS_FILE).c_str(), "no tag for the value: the file stays the same");
}

void test_settings_edit_functions() {
  requireFs();
  writeFile(SETTINGS_FILE, TEST_SETTINGS);
  timezone_offset = 0;
  work_mode_is_timer = false;
  auto_brightness = true;

  editTimezoneOffset("-5");
  TEST_ASSERT_EQUAL_INT8(-5, timezone_offset);
  TEST_ASSERT_TRUE(settingsContain("<timezoneHoursOffset>-5</timezoneHoursOffset>"));

  editWorkMode("timer");
  TEST_ASSERT_TRUE(work_mode_is_timer);
  TEST_ASSERT_TRUE(settingsContain("<workMode>timer</workMode>"));
  editWorkMode("rtc");
  TEST_ASSERT_FALSE(work_mode_is_timer);

  editAutoBrightness("false");
  TEST_ASSERT_FALSE(auto_brightness);
  TEST_ASSERT_TRUE(settingsContain("<autoBrightnessControl>false</autoBrightnessControl>"));

  TEST_ASSERT_TRUE(editManualBrightness("2"));
  TEST_ASSERT_EQUAL_UINT8(LIGHT_LEVELS[2][1], display_brightness);
  TEST_ASSERT_EQUAL_UINT8(LIGHT_LEVELS[2][1], last_display_brightness);
  TEST_ASSERT_TRUE(settingsContain("<manualBrightnessLevel>2</manualBrightnessLevel>"));
  const String before = readFile(SETTINGS_FILE);
  TEST_ASSERT_FALSE_MESSAGE(editManualBrightness("9"), "level 9 is rejected");
  TEST_ASSERT_EQUAL_STRING_MESSAGE(before.c_str(), readFile(SETTINGS_FILE).c_str(), "a rejected level changes nothing");

  timer_status = 0;
  editTimerDuration("90");
  TEST_ASSERT_TRUE_MESSAGE(timer_status == 1 && timer_duration == 90, "a new duration starts the timer");
  TEST_ASSERT_TRUE(settingsContain("<timerDuration>90</timerDuration>"));
}

void test_time_sync_mode_without_gps() {
  requireFs();
  writeFile(SETTINGS_FILE, TEST_SETTINGS);
  editTimeSyncMode("gps");
  TEST_ASSERT_FALSE_MESSAGE(set_time_with_gps, "no GPS module: GPS is never selected");
  TEST_ASSERT_TRUE_MESSAGE(settingsContain("<timeSyncMode>wifi</timeSyncMode>"), "no GPS module: the file stays the same");
}

void test_daylight_saving_switch_from_the_settings() {
  requireFs();
  requireRtc();
  writeFile(SETTINGS_FILE, TEST_SETTINGS);
  daylight_saving_enabled = true;
  daylight_saving_active = true;
  rtc.adjust(DateTime(at(2026, 7, 1, 12, 0, 5)));

  editDaylightSavingEnabled("false");
  TEST_ASSERT_FALSE(daylight_saving_enabled);
  TEST_ASSERT_TRUE(settingsContain("<daylightSavingEnabled>false</daylightSavingEnabled>"));
  assertRtcTime(at(2026, 7, 1, 11, 0, 5), "switched off in July: one hour back");

  editDaylightSavingEnabled("true");
  TEST_ASSERT_TRUE(daylight_saving_enabled);
  assertRtcTime(at(2026, 7, 1, 12, 0, 5), "switched on in July: one hour forward");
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
  saveBoardState();

  UNITY_BEGIN();
  RUN_TEST(test_settings_file_edit_changes_one_value);
  RUN_TEST(test_settings_file_edit_without_file_or_tag);
  RUN_TEST(test_settings_edit_functions);
  RUN_TEST(test_time_sync_mode_without_gps);
  RUN_TEST(test_daylight_saving_switch_from_the_settings);
  RUN_TEST(test_light_level_index);

  restoreBoardState();
  UNITY_END();
}

void loop() {}
