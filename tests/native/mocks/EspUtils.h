// Stand-in for the firmware's EspUtils.h in the native tests: Wi-Fi scans are simulated (each takes 150 ms of
// simulated time)
#pragma once
#include "Globals.h"
extern bool mock_router_visible;   // The saved BSSID answers the single-channel scan
extern int mock_scans;
inline int espScanNetworks(uint8_t = 0) { mock_scans++; mock_advance(150); return mock_router_visible ? 1 : 0; }
inline const uint8_t* espScanBssid(int) { static const uint8_t b[6] = {1, 2, 3, 4, 5, 6}; return b; }
inline uint8_t espScanChannel(int) { return 6; }
inline void espScanDelete() {}
inline bool espScanNeedsPassword(int) { return true; }
inline const char* espScanSsid(int) { return "Home"; }
inline void espStationSsid(char* b) { strcpy(b, WiFi.st == WL_CONNECTED ? "Home" : ""); }
inline void espClearConnectFailures() {}
inline bool espIsAuthFailure(int) { return false; }
inline void espEvictStations() {}
