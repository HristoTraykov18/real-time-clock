---
name: rtc-setup-launcher
description: Reference for rtc_setup.pyw and rtc_setup_utils.py, the Tkinter launcher that prepares Real_Time_Clock_Compile and runs PlatformIO builds, uploads and the serial monitor for the real-time-clock ESP8266/ESP32 firmware. Use when building or flashing a clock, changing the launcher, or debugging why a build or the web files came out wrong.
---

# rtc_setup — build and upload launcher

`rtc_setup.pyw` is a small Tkinter GUI in the root of the real-time-clock repo. It never builds the repo in place: it copies the sources into `Real_Time_Clock_Compile/`, edits the **copies** (debug flag, AP name and password, software update login, timezone, web-page addons, minification) and then runs PlatformIO Core against that folder in a separate terminal window. The repository sources stay untouched.

Files:
- `rtc_setup.pyw` — window (`SetupApp`), PlatformIO discovery, terminal spawning and command chaining.
- `rtc_setup_utils.py` — `CompileFolder` (all file preparation) and `StatusArea` (message block widget). Exports `PROJECT_FILE = "platformio.ini"`, `SECRETS_FILE = "rtc_secrets.ini"` and `SECRETS_EXAMPLE_FILE = "rtc_secrets.example.ini"`.
- `last_id.txt` — next clock ID to assign (plain integer, gitignored).
- `rtc_secrets.ini` — local credentials (gitignored): `[secrets]` with `ap_password`, `ota_user`, `ota_password`. `rtc_secrets.example.ini` is the committed template with placeholders (`ChangeMe1234`, `admin`).
- `Real_Time_Clock_Compile/` — generated build copy (gitignored).

For the firmware itself see `docs/rtc-firmware.md` (also used as the `real-time-clock-firmware` skill).

## 1. Requirements and launch

- Python 3 with Tkinter (the `venv` module and pip come with it). The Python packages of the launcher are listed in `requirements.txt` (the web-page minifiers `rjsmin` and `rcssmin`) and go into the repository's `.venv` folder, never system-wide: when the launcher starts, `start_in_venv()` checks them (`missing_requirements()`), and if any is missing asks once in a message box and installs them (`install_requirements()`: `python -m venv .venv`, then `pip install -r requirements.txt`; a failure is shown with pip's last 3 lines). The launcher then starts itself again from `.venv` (`pythonw.exe` on Windows) and the first window closes. The tests use the same `.venv` (`tests/README.md`).
- `rtc_secrets.ini` in the repo root; a firmware preparation fails without it ("rtc_secrets.ini not found. Copy rtc_secrets.example.ini and set the values"). Filesystem builds do not read it.
- PlatformIO Core, found in this order (`find_platformio()`): `platformio` or `pio` on PATH → `%PLATFORMIO_CORE_DIR%` or `~/.platformio/penv/Scripts/platformio.exe` (`bin/platformio` on Linux/macOS), the PlatformIO IDE venv → `python -m platformio` if installed in the running interpreter (swaps `pythonw.exe` for `python.exe` so output is visible). The result is cached after the first success.
- Run from the repo root: `pythonw rtc_setup.pyw` (or double-click). **All paths are relative to the current working directory** (`platformio.ini`, `data/`, `last_id.txt`, the compile folder), so launching from elsewhere shows "No environments found".
- Designed for Windows (author's machine); Linux/macOS paths exist but are secondary.

## 2. Window controls

| Control | Effect |
|---|---|
| **Test Environment** checkbox (called "RTC Info Messages" before Oct 2026) | Inverted variable: checked → `production=False` → debug serial output stays on, and in the copied `src/CoreUtils.cpp` and `src/DisplayUtils.cpp` the second `tm1637.showNumber()` argument 32 becomes 64 (test display hardware). Unchecked → `DEBUG_MESSAGES` set to `false` in the copied `Globals.h`, `showNumber()` untouched, and after a successful build the image is copied to `update/` (`UPDATE_FOLDER`, gitignored): `firmware.bin` → `update/<clock ID>.bin` (5 digits, e.g. `00053.bin`), `littlefs.bin` → `update/FS.bin`. Checked by default. |
| **Clock ID** row | Shown while Test Environment is unticked (production): `toggle_test_environment()` reads `last_id.txt` and shows a `Clock ID: - 00068 +` stepper (1–99999); every production firmware build uses that ID. If the file is missing or empty, a status message appears and Test Environment is ticked again (no production build without an ID). Ticked: row hidden, no ID (repository access point `Test` / `Test1234`). The separate "Edit Clock ID" checkbox was removed in Oct 2026. |
| **Timezone offset** stepper | −12…+12, wraps around, default **+2**. Written only into the copied `espSettings.xml` (filesystem build). |
| **Processor** switch | `ToggleSwitch` (see below): ESP32 (default) / ESP8266, values `esp32` / `esp8266` = the plain environments in `platformio.ini` (`PLATFORMS`). Replaced the environment combobox in Oct 2026. |
| **Modules** grid | Checkboxes from `MODULES` in a grid of `MODULE_COLUMNS = 3` columns, alphabetical row by row (today one row: Brightness, GPS, Temperature), all unticked by default. The Audio Module checkbox sits below the grid. |
| **Audio Module** checkbox | Unticked by default. Ticking it sets the Processor switch to ESP32 and disables it, and shows the Base / Extended `ToggleSwitch` under the checkbox (`AUDIO_VERSIONS`), set to Base and disabled until the extended version exists. Unticking hides that switch and enables the Processor switch again. The audio module code itself is not implemented yet. |
| **Auto-Upload** checkbox (above the build buttons) | Default on: the upload starts right after a successful build, without a prompt. Off: "Upload now? [Y/n]" is asked first. |
| **Build and Upload Firmware** | Prepare firmware folders → `pio run` → upload (auto or after the prompt) `pio run -t upload` → optional monitor. |
| **Include Network Info** checkbox (between the two build buttons) | Unticked by default. Ticking it shows `SSID:` and `PASS:` inputs below it (their space is reserved, see `reserve_space()`). When it is ticked and the SSID is not blank, the file system build writes `data/creds.txt` (`network_info()` → `CompileFolder(network=...)` → `write_network_info()`), so the clock connects to that network after the upload. `network_info_error()` stops the build first when the SSID is over 32 bytes, the password is neither empty (open network) nor 8–64 characters, or either holds a line break. A production file system build with network info copies `littlefs.bin` to `update/` as `FS_with_creds.bin` instead of `FS.bin` (for clocks on the same network). The firmware build ignores the inputs. |
| **Build and Upload File System** | Prepare `data/` → `pio run -t buildfs` → upload (auto or after the prompt) `pio run -t uploadfs` → optional monitor. A failed upload (either button) asks "Upload failed. Retry? [Y/n]" until it succeeds or N is answered; a failed build ends the task without a retry prompt. |
| **Auto-Monitor** checkbox | Appends `pio device monitor` to the same terminal after a successful upload. Default on. |
| **Serial Monitor** | Opens a monitor only, against the repo root `platformio.ini` and the plain platform environment (`esp32` / `esp8266`; board, speed and filters do not depend on the modules), no preparation. The Auto-Monitor step uses the same. |
| Status area | Green progress lines or red error, auto-cleared after 5 s (`SHOW_DURATION`). Reserves 11 text lines (`StatusArea.HEIGHT`), the longest report (a production file system build with long module names; it also had room for the minifier install line, which is gone since the packages moved to `.venv`); raise it when reports get longer, because the window has a fixed size and longer text is cut off. |

The three action buttons are disabled while the spawned terminal is open (polled every 500 ms) and re-enabled when it closes.

Look (`set_colors()`, Oct 2026): window background `#333` (`WINDOW_BACKGROUND`), white text (`TEXT_COLOR`), both set for Tk widgets through the option database (`*Background`, `*Foreground`, plus `#555` active background). Checkboxes are `ttk.Checkbutton`s in the `clam` theme: white box, red X (`indicatorforeground = ACCENT_RED = #f02`, the web UI red); `style.map` keeps the background and the white box on hover and press.

`ToggleSwitch` (in `rtc_setup_utils.py`): `[left caption] [44x22 canvas track] [right caption]` bound to a `StringVar` holding one of two values. Clicking the track flips it, clicking a caption selects that side. A red square (16 px) slides to the selected side in 8 steps of 15 ms, also when the variable is set from code (variable trace). `set_enabled(False)`: track `#888`, square `#333`, clicks ignored.

The Clock ID row, the Base / Extended switch and the network info inputs sit in fixed-size slot frames (`reserve_space()`: the slot gets the content's size once, then `pack_propagate(False)`), so they keep their space while hidden and the window never resizes; `center_window()` runs only at start-up.

## 3. What preparation does (`CompileFolder`)

`CompileFolder(platform, modules, timezone, clock_id=None, production=False, network=None)`: `platform` is `esp32`/`esp8266`, `modules` a list of `(token, section)` pairs from `MODULES` (alphabetical) and, last, `AUDIO_VERSIONS`. Property `environment` = `<platform>_<tokens>` or `<platform>_only` (e.g. `esp32_bright_temp_audio_base`); built by `SetupApp.compile_folder()`. Each step appends a line to `report`. Each build only refreshes the folders it owns, so a firmware build never wipes `data/` and vice versa. `Real_Time_Clock_Compile/.pio` (PlatformIO cache) is always kept. `platformio.ini` is copied in on every preparation.

### `prepare_firmware()` — folders `include`, `lib`, `src`
1. `reset_folder` deletes only those three folders in the compile copy, `copy_sources` copies them fresh plus `platformio.ini`.
2. `write_build_config` (both preparations, right after the copy): writes `rtc_build.ini` (`BUILD_CONFIG_FILE`) into the compile folder with `[env:<environment>]`: `extends = env:<platform>`; `build_flags`, `lib_deps`, `build_src_filter` = the platform value followed by the selected sections' `build_flags` / `lib_deps` / `src_filter`; `lib_ignore` = the `lib_ignore_off` of every unselected module section. `platformio.ini` loads it through `extra_configs = rtc_build*.ini`. Raises `ValueError` for an audio section on a platform other than the ESP32. Report line `Build environment <name> written to rtc_build.ini`.
3. `set_debug_messages`: when production, regex `DEBUG_MESSAGES = true` → `false` in `include/Globals.h`.
4. `set_test_display`: when not production, in `TEST_DISPLAY_SOURCES` (`src/CoreUtils.cpp`, `src/DisplayUtils.cpp`) regex `(?m)^([^/\n]*?\btm1637\.showNumber\([^,()]*,\s*)32\b` → `\g<1>64`. Only the value 32 changes, one call per line, and calls after a `//` comment (the commented OSRAM variants) are left alone. Report line `Test display: showNumber() colon value 32 changed to 64`.
5. `set_credentials`: reads `rtc_secrets.ini` through `read_secrets()` and writes into the copied `include/Globals.h`:
   - always `OTA_USER` and `OTA_PASS` (the repo holds the placeholders `admin` / `ChangeMe1234`);
   - with a clock ID also `ESP_SSID` → `"NBG_CLOCK_%05d"` and `ESP_PASS` → `ap_password`. Without an ID the repo access point values (`Test`/`Test1234`) ship.
   - `read_secrets()` uses `ConfigParser(interpolation=None)` (passwords may contain `%`) and rejects missing values, quotes, backslashes, non-printable or non-ASCII characters, and an `ap_password` outside 8–63 characters (WPA2 limits). Values are inserted with a callable `re.sub` replacement, so no regex escaping applies.
6. `set_version`: writes `CURRENT_VERSION` in the copied `include/Globals.h` as `version_label` = `read_version()` + `-` + `p1`/`p2` (`PLATFORM_CODES`) + the module letters in the order of `MODULE_LETTERS` (`b`, `t`, `g`, `a1`, `a2`; tokens of the environment) or `n`, report line `Version 4.2.1-p2btg`. `read_version()` returns the first line of `version_log.txt` (`VERSION_LOG_FILE`, read as UTF-8 with an optional BOM) and fails the preparation when the file is missing or the line is not `<number>.<number>.<number>`; a missing `CURRENT_VERSION` in `Globals.h` fails it too.

### `prepare_filesystem()` — folder `data`
1. Reset and copy `data/`, skipping `*.old.*` and `*Addon.*` files, then `write_build_config` (the file system targets need the generated environment too).
2. `edit_timezone`: regex replaces the `<timezoneHoursOffset>` value in `data/espSettings.xml`. Then `write_network_info`: with network info, writes `data/creds.txt` as `<SSID>\n<password>\nfalse` (the firmware's `loadNetworkInfo()` layout: SSID, password, hidden flag; no line break at the end, which the firmware would read as an empty channel). The clock adds the channel and BSSID after its first connection. Without network info no `creds.txt` is written, and the upload replaces the clock's file system, so a saved network is removed.
3. `add_addon_content` for `body.html`, `mainScript.js`, `mainStyle.css` (`WEBPAGE_MAIN_FILES`):
   - Active modules = tokens of the generated environment name that are in `MODULE_TOKENS = ["audio", "bright", "gps", "temp"]` (e.g. `esp32_gps_temp_audio_base` → `gps`, `temp`, `audio`). Addon files are named after the token: `gpsAddon.html`, `brightAddon.js`, ...
   - HTML: each `<!-- PLACEHOLDER FOR <name> -->…<!-- END OF PLACEHOLDER FOR <name> -->` block is replaced by the file `data/<name>` when the module (`<name>` text before `Addon`, lower-cased) is active and the file exists; otherwise the default content between the markers stays and only the marker comments are removed.
   - JS/CSS: everything after `/* END OF MAIN <filename> FILE */` is dropped (the marker too), then `data/<module>Addon.js|.css` of each active module is appended.
   - Today only `gpsAddon.html` exists: GPS builds get a working GPS/Wi-Fi toggle, other builds keep a disabled Wi-Fi-only toggle.
4. `minify_webpage_files`: every `.js` file goes through `rjsmin.jsmin` and every `.css` file through `rcssmin.cssmin` (real tokenizers: strings, template literals, regex literals and newlines needed for automatic semicolon insertion are preserved). The packages come from `import_minifiers()`, which only imports them (the launcher installed them into `.venv` at start); when they are missing it raises `RuntimeError`, so the preparation stops and no unminified files are uploaded. `index.html` is minified to one line by `minify_index_page()`: its script goes through `rjsmin.jsmin`, then the line breaks jsmin keeps after a closing brace are dropped (so every statement in the scripts of `index.html` must end with a semicolon), and the markup loses comments and the whitespace between tags. `body.html` is not minified. Last, `index.html`, `body.html`, `mainScript.js` and `mainStyle.css` get a gzip copy `<name>.gz` next to them (level 9, timestamp 0, so the same input gives the same file; `COMPRESSED_FILES`), and the report line reads "Webpage files optimized and compressed". The unpacked files stay in the file system as the fallback for browsers that cannot unpack. Sizes in Oct 2026: `mainScript.js` 32.9 → 26.1 KB, `mainStyle.css` 19.9 → 13.9 KB.

Failures raise; the launcher shows "Failed to prepare the compile folder" with the exception text and does not start PlatformIO. Already-written lines remain in the status area.

### Clock ID bookkeeping
After a **successful firmware preparation** of a production build (Test Environment unticked), `save_and_increment_clock_id()` increments the ID and writes it to `last_id.txt`. Filesystem builds never consume an ID.

## 4. Terminal command chain

Since Oct 2026 the terminal runs a Python step runner instead of a cmd/bash one-liner (`command_chain()` and the `choice` prompts were removed):
- `launch_terminal_task(title, steps)` takes dicts `{"arguments": [...], "prompt": str|None, "retry_prompt": str|None}`, prefixes the PlatformIO command and calls `spawn_terminal()`.
- `spawn_terminal()` writes `{"title", "steps": [{"command", "prompt", "retry_prompt"}]}` to a temp JSON file (`rtc_task_*.json`) and starts `[console_python(), TASK_RUNNER, "--run-task", <file>]`. `TASK_RUNNER` is `rtc_setup_utils.py` itself (`__main__` block). Windows: new console (`CREATE_NEW_CONSOLE`). Linux/macOS: first of `x-terminal-emulator -e`, `gnome-terminal --`, `xterm -e`; without one the runner starts detached and every prompt counts as no.
- `console_python()` returns `python.exe` next to `pythonw.exe` (a .pyw has no console); also used by `find_platformio()`.
- `run_terminal_task(path)` (in `rtc_setup_utils`): reads and deletes the task file, sets the window title (`SetConsoleTitleW` / OSC escape), runs `run_step()` per step and stops at the first failed or declined step, catches Ctrl+C (`Stopped`, e.g. leaving the monitor), then waits for "Press Enter to close".
- `run_step(step)`: a `{"copy": [[source, destination], ...]}` step runs `copy_files()` (creates the folders, prints each copy; a failed copy is printed but the task goes on, so it never blocks the upload). Otherwise asks `prompt` first if set; runs the command; on a non-zero exit asks `retry_prompt` (if set) and repeats until success or N.
- `ask()`: `[Y/n]` prompt; Enter, Y or anything except n/N is yes; EOF is no. (The old Windows `choice /c YN` ignored Enter, which is why Enter did not work as Y.)
- Steps built by `run_build_and_upload`: build (no prompt, no retry) → copy to `update/` (production builds only, names from `update_copy_names()`) → upload (`prompt` = None with Auto-Upload, else "Upload now?"; `retry_prompt` = "Upload failed. Retry?") → monitor if Auto-Monitor. `run_monitor` sends one monitor step.

Equivalent manual commands (from the repo root, after a preparation wrote `Real_Time_Clock_Compile/rtc_build.ini` for `esp8266_bright_temp`):
```
pio run -d Real_Time_Clock_Compile -e esp8266_bright_temp
pio run -d Real_Time_Clock_Compile -e esp8266_bright_temp -t upload
pio run -d Real_Time_Clock_Compile -e esp8266_bright_temp -t buildfs
pio run -d Real_Time_Clock_Compile -e esp8266_bright_temp -t uploadfs
pio device monitor -d . -e esp8266
```
(Preparation must have been run first, or the compile folder holds stale sources.)

## 5. Typical workflows

- **First use on a machine**: copy `rtc_secrets.example.ini` to `rtc_secrets.ini` and set the access point password and the software update login. The first start offers to create `.venv` with the minifiers (internet access needed once).
- **New clock**: untick Test Environment for production (check the clock ID it shows), set timezone, select the processor and tick the fitted modules, Build and Upload Firmware, then Build and Upload File System. Both are needed on a blank board.
- **Firmware-only update**: firmware button only; settings and saved Wi-Fi on the device survive. Over the air is also possible: build, then upload `Real_Time_Clock_Compile/.pio/build/<env>/firmware.bin` through the clock's update page (port 1394, `/sourceControl`).
- **Web UI or default-settings change**: filesystem button.
- **Debugging**: keep Test Environment ticked (also switches the display colon value to 64) and Auto-Monitor on; the monitor uses 115200 baud with the platform exception decoder.

## 6. Extending the launcher

- New platform: add a plain `[env:<platform>]` to `platformio.ini` and an entry to `PLATFORMS`.
- New module: add a section with the four options (`build_flags`, `lib_deps`, `src_filter`, `lib_ignore_off`) to `platformio.ini`, exclude its sources in `[filters]`, add `label: (token, section)` to `MODULES` (it appears in the list automatically), and add its token to `MODULE_TOKENS`; name addon files `<token>Addon.html/.js/.css` so `<name>.split("Addon")[0].lower()` equals the token; add a placeholder block in `body.html` for HTML addons.
- New web file needing addons: add it to `WEBPAGE_MAIN_FILES` and end it with `/* END OF MAIN <filename> FILE */`.
- New substitution in a copied source: add a method using `apply_substitutions(path, (pattern, replacement), ...)`, call it from `prepare_firmware()` or `prepare_filesystem()`, append a `report` line.
- New secret (a value that must not be committed): add its key to the tuple in `read_secrets()`, a placeholder constant in `Globals.h`, a substitution in `set_credentials()`, and the key to `rtc_secrets.example.ini`.
- Keep writes inside `COMPILE_FOLDER`; that invariant is what keeps the repo clean.

## 7. Known behaviour and limitations (Oct 2026 review)

Accepted as is (the launcher is a convenience tool):
- **The clock ID is consumed when preparation succeeds**, before PlatformIO runs. A failed build or a declined upload still increments `last_id.txt`.
- **Working-directory dependence**: launching from another folder finds no environments and writes the compile folder in the wrong place.
- **Timezone only reaches the device through the filesystem upload**; a firmware-only flash keeps the old timezone.
- **`uploadfs` replaces the whole LittleFS partition**: the device loses `/creds.txt` (saved Wi-Fi) and any settings changed from the web UI, which reset to `data/espSettings.xml` plus the chosen timezone. A full/partial erase option is planned (TODO.md).
- The Serial Monitor button uses the repo root `platformio.ini`, not the compile copy; fine unless the two diverge.

Open:
- [Certain] The access point password and the software update login used before Oct 2026 are in the public git history. Clocks flashed before the move to `rtc_secrets.ini` keep them until reflashed; new values only take effect for new builds.
