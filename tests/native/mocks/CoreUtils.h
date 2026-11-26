// Stand-in for the firmware's CoreUtils.h in the native tests
#pragma once
#include "Globals.h"
#include "DisplayUtils.h"
inline void applyTimeUpdate(long) {}
extern int mock_time_syncs;
inline bool autoUpdateTime(bool = false) { mock_time_syncs++; return true; } // Counted: test 9 checks the reconnect does not sync the time
