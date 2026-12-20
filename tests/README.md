# Tests

No mocks: rtc_setup is tested on the PC, the firmware on a connected board.

## PC tests

All PC tests start from one script and run on Windows and Linux:

```
python tests/run_tests.py                       # setup stage
python tests/run_tests.py --builds              # also every platform/module build (long)
python tests/run_tests.py --only setup -- -k creds   # one stage; arguments after -- go to pytest
```

Options: `--only setup,build`, `--builds`, `--yes` (install without asking; set automatically when the `CI` variable is set).

### What the runner sets up

Every Python package goes into the repository's `.venv` (never system-wide), the same one `rtc_setup` uses. Before the first stage the runner checks:

| What | Where it comes from | Missing |
|---|---|---|
| `tests/requirements.txt` (includes the launcher's `requirements.txt`) | pip, into `.venv` | listed, installed after one confirmation; the runner then starts again from `.venv` |
| Tkinter (setup stage) | part of Python (Windows installer option "tcl/tk and IDLE", Linux `python3-tk`) | reported |
| Display (setup stage, Linux) | `DISPLAY`, or `xvfb-run` from the `xvfb` package | reported |
| PlatformIO (build stage) | the PlatformIO IDE extension in VS Code (or `pio` on PATH) | reported |

### Stages

| Stage | Folder | What it checks |
|---|---|---|
| setup | `tests/setup` | `rtc_setup` on a copy of the repository: `creds.txt` of "Include Network Info", version label of every platform/module combination, `CURRENT_VERSION` in the copied `Globals.h` ("dev" kept in the repository), `version_log.txt` format and errors, test environments hidden from the window, the window layout, network input validation |
| build | `tests/build` | Every platform and module combination (GPS included, audio left out) built through `rtc_setup`'s `CompileFolder` (runs only with `--builds` or `--only build`). Not written yet |

## Board tests (`tests/pio`)

Tests that run on a connected ESP32 or ESP8266, with the real firmware code and libraries (Unity on the chip):

```
python tests/run_pio_tests.py                     # the connected board (one at a time)
python tests/run_pio_tests.py --platform esp8266  # only accept an ESP8266
python tests/run_pio_tests.py --port COM5         # skip the search
```

The runner checks the `.venv` like `run_tests.py`, finds the board by asking each serial port with esptool which chip answers (the boards' USB chips look the same), then runs `pio test -e hwtest_esp32` or `hwtest_esp8266` (`test_dir = tests/pio` in platformio.ini). PlatformIO builds the tests with the firmware sources except `main.cpp` (each test has its own `setup()`), uploads them and reads the Unity results from the serial port. The board keeps the test firmware afterwards.

Needs: the board on USB with its DS3231 RTC connected (the time tests fail with "RTC (DS3231) not found" otherwise), PlatformIO, and the board's USB-serial driver.

| Folder | What it checks |
|---|---|
| `test_logic` | Daylight saving: the last Sunday of March and October for several years, the period boundaries (March from 3:00 standard time on the last Sunday, October until 2:00), `daylightSavingChange()` on the RTC. Time updates: `applyTimeUpdate()` with timezone offsets (UTC+2, UTC-5) and daylight saving on and off, read back from the RTC. The timer countdown. The settings file: every value read at start (`getInitialClockSettings()`), invalid or missing values, `editSettingsFile()` changing exactly one value, the `edit*` functions, `lightLevelIndex()` |

The tests set the RTC to their own dates and write their own settings file; at the end they put back the RTC time (plus the seconds the run took) and the original settings file. A board that resets in the middle of the run keeps the test values: set the time through the web UI and upload the file system again.

## Diagrams

In `diagrams/`: `test_runner_overview.png` (PC runner and stages), `setup_test_workflow.png` (setup stage), `board_test_workflow.png` (board tests).

## Not covered here

- GPS (build check only) and audio.
- The end-to-end tests (`tests/e2e`, including the page checks) and the per-file board test folders. Not written yet.
