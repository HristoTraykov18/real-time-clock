# Tests

All PC tests start from one script and run on Windows and Linux:

```
python tests/run_tests.py                     # native, setup and web stages, web in Chromium
python tests/run_tests.py --browser all       # web stage in Chromium, Firefox and WebKit
python tests/run_tests.py --builds            # also every platform/module build (long)
python tests/run_tests.py --only web -- -k loader   # one stage; arguments after -- go to pytest
```

Options: `--only native,setup,web,build`, `--builds`, `--browser chromium|firefox|webkit|all`, `--headed` (show the browser), `--yes` (install without asking; set automatically when the `CI` variable is set).

## What the runner sets up

Every Python package goes into the repository's `.venv` (never system-wide), the same one `rtc_setup` uses. Before the first stage the runner checks:

| What | Where it comes from | Missing |
|---|---|---|
| `tests/requirements.txt` (includes the launcher's `requirements.txt`) | pip, into `.venv` | listed, installed after one confirmation; the runner then starts again from `.venv` |
| Playwright's Chromium, Firefox, WebKit | Playwright's own builds, into `.venv/ms-playwright` (never the browsers installed on the PC) | listed, downloaded after one confirmation; only the engines the run uses |
| PlatformIO | the PlatformIO IDE extension in VS Code (or `pio` on PATH) | reported |
| C++ compiler (native stage) | MinGW-w64 on Windows (e.g. MSYS2, `bin` on PATH), `g++` on Linux | reported |
| Tkinter (setup stage) | part of Python (Windows installer option "tcl/tk and IDLE", Linux `python3-tk`) | reported |
| Display (setup stage, Linux) | `DISPLAY`, or `xvfb-run` from the `xvfb` package | reported |

`PLAYWRIGHT_BROWSERS_PATH`, when set, overrides the browser folder.

## Stages

| Stage | Folder | What it checks |
|---|---|---|
| native | `tests/native` | Firmware code compiled for the PC with PlatformIO (`pio test -e native`, Unity). `prepare_sources.py` copies `include/` and `src/` into the build folder, leaving out the headers that `tests/native/mocks/` replaces (`Globals.h`, `CoreUtils.h`, `EspUtils.h`), so the real `NetworkUtils.cpp` and `DisplayUtils.cpp` run against simulated time, scans and Wi-Fi. `test_network`: background reconnect gives way to a phone, web UI reconnect and "Conn", `manageStaReconnect()` back-off, `creds.txt` in the layout `rtc_setup` writes |
| setup | `tests/setup` | `rtc_setup` on a copy of the repository: `creds.txt` of "Include Network Info", version label of every platform/module combination, `CURRENT_VERSION` in the copied `Globals.h` ("dev" kept in the repository), `version_log.txt` format and errors, test environments hidden from the window, the window layout, network input validation, and the steps of a file system build (`FS_with_creds.bin` / `FS.bin` / no copy) with the terminal replaced |
| web | `tests/web` | The web page of an ESP32 build with Brightness and Temperature, built by `rtc_setup`'s own code, served by `mock_server.py` (a fake clock: page files with Range, gzip copies, `rtcId` cookie, `/settings`, `/info`, `/networks`, and faults on request). `test_loader.py`: 16 damaged-transfer scenarios (cuts, drops, ignored Range, wrong 206 start, stalls, slow link), page byte-exact; gzip transport and fallbacks. `test_cache.py`: page files cached per clock boot (30 days), networks list (1 day, "Последно обновяване:" row). `test_page.py`: two tabs without the audio module, confirmed checkboxes (a box changes only after the clock answers), info panel version |
| build | `tests/build` | Every platform and module combination (GPS included, audio left out) built through `rtc_setup`'s `CompileFolder` (runs only with `--builds` or `--only build`). Not written yet |

When a browser test fails, `save_on_failure` (`tests/web/conftest.py`) saves a screenshot of each page the test still had open and the browser errors it collected (uncaught script errors, console errors and warnings) in `.test-output/web-failures/` (ignored by git), named after the test. The folder is emptied at the start of every run, so it holds only the failures of the last run; passing tests save nothing.

Diagrams of how the runners, the stages and the files connect are in `diagrams/`: `test_runner_overview.png` (runner and stages), `native_test_workflow.png`, `setup_test_workflow.png` and `web_test_workflow.png` (one per stage), `board_test_workflow.png` (board tests).

The loader's "trickle" scenarios allow a resumed request to start at most 1 KB before the bytes sent. Under heavy CPU load the browser can drop more and those two scenarios fail; run them on an idle PC.

## Board tests (`tests/pio`)

Tests that run on a connected ESP32 or ESP8266, with the real firmware code and libraries (Unity on the chip):

```
python tests/run_pio_tests.py                     # the connected board (one at a time)
python tests/run_pio_tests.py --platform esp8266  # only accept an ESP8266
python tests/run_pio_tests.py --port COM5         # skip the search
```

The runner checks the `.venv` like `run_tests.py`, finds the board by asking each serial port with esptool which chip answers (the boards' USB chips look the same), then runs `pio test -e hwtest_esp32` or `hwtest_esp8266` with `PLATFORMIO_TEST_DIR=tests/pio` (platformio.ini names only one test folder, `tests/native`). PlatformIO builds the tests with the firmware sources except `main.cpp` (each test has its own `setup()`), uploads them and reads the Unity results from the serial port. The board keeps the test firmware afterwards.

Needs: the board on USB with its DS3231 RTC connected (the time tests fail with "RTC (DS3231) not found" otherwise), PlatformIO, and the board's USB-serial driver.

| Folder | What it checks |
|---|---|
| `test_logic` | Daylight saving: the last Sunday of March and October for several years, the period boundaries (March from 3:00 standard time on the last Sunday, October until 2:00), `daylightSavingChange()` on the RTC. Time updates: `applyTimeUpdate()` with timezone offsets (UTC+2, UTC-5) and daylight saving on and off, read back from the RTC. The timer countdown. The settings file: every value read at start (`getInitialClockSettings()`), invalid or missing values, `editSettingsFile()` changing exactly one value, the `edit*` functions, `lightLevelIndex()` |

The tests set the RTC to their own dates and write their own settings file; at the end they put back the RTC time (plus the seconds the run took) and the original settings file. A board that resets in the middle of the run keeps the test values: set the time through the web UI and upload the file system again.

## Not covered here

- Audio and GPS modules (no tests yet).
- The end-to-end tests (`tests/e2e`) and the hardware checks in `tests/pio` (RTC, display, sensors, flash, Wi-Fi). Not written yet.
