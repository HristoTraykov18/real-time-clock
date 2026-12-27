// Tests of ServerUtils on the board: the reply text of a time sync. The request handlers are covered by the E2E
// HTTP checks
#include "../board_test_helpers.h"
#include "ServerUtils.h"


void test_create_reply() {
  const char* prefix = "Часовникът е свързан с мрежа";
  TEST_ASSERT_EQUAL_STRING(
    "Часовникът е свързан с мрежа Test1.\nУспешна актуализация на времето през Интернет!",
    createReply(prefix, "Test1", true));
  TEST_ASSERT_EQUAL_STRING(
    "Часовникът е свързан с мрежа Test1.\nНеуспешна актуализация на времето, моля опитайте отново!",
    createReply(prefix, "Test1", false));

  // The longest SSID (32 bytes: 16 Cyrillic letters) still fits the reply buffer whole
  const char* ssid = "ДДДДДДДДДДДДДДДД";
  String expected = String(prefix) + " " + ssid + ".\nНеуспешна актуализация на времето, моля опитайте отново!";
  TEST_ASSERT_EQUAL_STRING(expected.c_str(), createReply(prefix, ssid, false));
}


void setUp() {}
void tearDown() {}

void setup() {
  delay(2000); // Time for the serial connection after the reset

  UNITY_BEGIN();
  RUN_TEST(test_create_reply);
  UNITY_END();
}

void loop() {}
