# Tests

No mocks: rtc_setup is tested on the PC, the firmware on a connected board.

## PC tests

All PC tests start from one script and run on Windows and Linux:

```
python tests/run_tests.py                       # setup stage
python tests/run_tests.py --builds              # also every platform/module build, production (long)
python tests/run_tests.py --builds --dev        # the builds also as test environments (twice as long)
python tests/run_tests.py --only setup -- -k creds   # one stage; arguments after -- go to pytest
```

Options: `--only setup,build`, `--builds`, `--dev` (with the build stage only), `--yes` (install without asking; set automatically when the `CI` variable is set).

### What the runner sets up

Every Python package goes into the repository's `.venv` (never system-wide), the same one `rtc_setup` uses. Before the first stage the runner checks:

| What | Where it comes from | Missing |
|---|---|---|
| `tests/requirements.txt` (includes the launcher's `requirements.txt`) | pip, into `.venv` | listed, installed after one confirmation; the runner then starts again from `.venv` |
| Tkinter (setup and build stages) | part of Python (Windows installer option "tcl/tk and IDLE", Linux `python3-tk`) | reported |
| Display (setup stage, Linux) | `DISPLAY`, or `xvfb-run` from the `xvfb` package | reported |
| PlatformIO (build stage) | the PlatformIO IDE extension in VS Code (or `pio` on PATH) | reported |

### Stages

| Stage | Folder | What it checks |
|---|---|---|
| setup | `tests/setup` | `rtc_setup` on a copy of the repository: `creds.txt` of "Include Network Info", version label of every platform/module combination, `CURRENT_VERSION` in the copied `Globals.h` ("dev" kept in the repository), `version_log.txt` format and errors, test environments hidden from the window, the window layout, network input validation |
| build | `tests/build` | Every platform and module combination (GPS included, audio left out: 16 builds) prepared by `rtc_setup`'s `CompileFolder` in a repository copy, then built by PlatformIO: firmware and file system (runs only with `--builds` or `--only build`). Production builds (debug messages off, as released); with `--dev` also the test environment builds (debug messages on, as uploaded during development: 32 builds). The end of the run shows a table (environment, build type, version label, firmware, flash and RAM use, file system, time), also saved to `.test-output/build_report.md` |

The builds run in a temporary repository copy, deleted by pytest later. Every build compiles in full: PlatformIO clears its build folder whenever `rtc_build.ini` changes, which happens before every build. About 50 s per ESP32 build and 20 s per ESP8266 build: 10 minutes for the production builds, 20 with `--dev` (the first run also downloads the toolchains).

## Board tests (`tests/pio`)

Tests that run on a connected ESP32 or ESP8266, with the real firmware code and libraries (Unity on the chip):

```
python tests/run_pio_tests.py                     # the connected board (one at a time)
python tests/run_pio_tests.py --platform esp8266  # only accept an ESP8266
python tests/run_pio_tests.py --port COM5         # skip the search
```

The runner checks the `.venv` like `run_tests.py`, finds the board by asking each serial port with esptool which chip answers (the boards' USB chips look the same), then runs `pio test -e hwtest_esp32` or `hwtest_esp8266` (`test_dir = tests/pio` in platformio.ini). Every `test_*` folder is its own test program: PlatformIO builds it with the firmware sources except `main.cpp` (each test has its own `setup()`) and with the Brightness and Temperature modules, uploads it and reads the Unity results from the serial port. The board keeps the last test firmware afterwards.

Prerequisites: the board on USB with its DS3231 RTC, TM1637 display, DS18B20 sensor and light sensor connected; the networks **Test1** (visible) and **Test2** (hidden), password `Test1234`, both with internet; PlatformIO and the board's USB-serial driver. A missing RTC or sensor fails the tests that need it.

| Folder | Firmware file | What it checks |
|---|---|---|
| `test_core` | `CoreUtils.cpp` | The last Sunday of March and October for several years; the daylight saving period (March from 3:00 standard time, October until 2:00); `applyTimeUpdate()` with timezone offsets and daylight saving on and off; `daylightSavingChange()` on the RTC; the timer countdown; every setting read at start, an invalid or missing value. No Wi-Fi needed |
| `test_config` | `ConfigUtils.cpp` | `editSettingsFile()` changing exactly one value, without a file or tag; every `edit*` function; the time sync mode without a GPS module; daylight saving switched off and on from the settings; `lightLevelIndex()` |
| `test_display` | `DisplayUtils.cpp` | The connect blink (6 steps, before and after a time sync, automatic brightness paused and restored); Conn ending a running blink and changing nothing without one; the display update in timer and RTC mode. The display cannot be read back, so the tests check the brightness and state left behind |
| `test_network` | `NetworkUtils.cpp` | `parseBssid()`; `creds.txt` in rtc_setup's layout, with a trailing line break and in the firmware's own layout; the soft access point; scans (Test1 found, hidden Test2 and Test0 not); a wrong password saves nothing; connecting saves the channel and BSSID; the fast-connect cache; reconnecting with and without a saved network; the hidden Test2; a full time sync (`updateTime()`: NTP, then the RTC) |
| `test_server` | `ServerUtils.cpp` | `createReply()`, including the longest SSID. The request handlers are covered by the E2E HTTP checks |
| `test_brightness` | `BrightnessModule.cpp` | Automatic brightness picks a light level; it changes nothing while off or while the connect blink runs, and sets the level at the first reading after either. The sensor value itself is not checked |
| `test_temperature` | `TemperatureModule.cpp` | The DS18B20 answers with a reading from -79 to 99 °C; the display shows the time for 7 seconds, then the temperature for 4 |

`board_test_helpers.h` holds what the folders share: it saves the RTC time, the settings file and `creds.txt` before the tests and puts them back after them (the RTC plus the seconds the run took), and starts Wi-Fi the way the firmware does. A board that resets in the middle of a run keeps the test values: set the time through the web UI and upload the file system again.

## Diagrams

In `diagrams/`: `test_runner_overview.png` (PC runner and stages), `setup_test_workflow.png` (setup stage), `build_test_workflow.png` (build stage), `board_test_workflow.png` (board tests).

## Not covered here

- GPS (build check only) and audio.
- What the display shows and the HTTP handlers: the end-to-end tests (`tests/e2e`, including the page checks), not written yet.
- A phone joining the clock's network during a connect attempt, and damaged page file transfers: not tested.
