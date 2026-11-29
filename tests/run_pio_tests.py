"""
Runs the board tests (tests/pio) on a connected ESP32 or ESP8266: PlatformIO builds them with the real firmware
sources and libraries, uploads them to the board and reads the results from its serial port. The board keeps the
test firmware afterwards.
"""

import argparse
import os
import subprocess
import sys

import _env

ENVIRONMENTS = {"esp32": "hwtest_esp32", "esp8266": "hwtest_esp8266"}  # [env:hwtest_*] in platformio.ini


def parse_arguments():
    parser = argparse.ArgumentParser(description="Runs the board tests (tests/pio) on a connected board.")
    parser.add_argument("--platform", choices=ENVIRONMENTS, help="Only use a board of this platform")
    parser.add_argument("--port", help="Serial port of the board (default: found by asking each port)")
    parser.add_argument("--yes", action="store_true", help="Install missing packages without asking")
    return parser.parse_args()


def chip_on(port):
    """ "esp32", "esp8266" or None: asks the chip on the port through esptool (the boards' USB chips look the same) """
    try:
        result = subprocess.run([sys.executable, "-m", "esptool", "--port", port, "chip-id"],
                                capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return None

    output = result.stdout + result.stderr

    if "ESP8266" in output:
        return "esp8266"

    if "ESP32" in output:
        return "esp32"

    return None


def find_board(port, platform):
    """ (port, platform) of the one board to test; stops with an explanation when there is none or more than one """
    from serial.tools import list_ports  # pyserial, installed into the .venv by _env

    ports = [port] if port else [p.device for p in list_ports.comports()]
    boards = [(p, chip) for p in ports for chip in [chip_on(p)] if chip and (platform is None or chip == platform)]

    if not boards:
        wanted = {"esp32": "ESP32", "esp8266": "ESP8266"}.get(platform, "ESP32 or ESP8266")
        _env.fail(f"No {wanted} board found on the serial ports ({', '.join(ports) or 'none'}). Connect it over USB.")

    if len(boards) > 1:
        _env.fail("More than one board found: " + ", ".join(f"{p} ({chip})" for p, chip in boards) +
                  ". Connect one at a time, or choose with --port.")

    return boards[0]


def main():
    arguments = parse_arguments()
    platformio = _env.prepare(arguments.yes, tools=("platformio",))
    port, platform = find_board(arguments.port, arguments.platform)
    print(f"Board: {platform.upper()} on {port}", flush=True)

    # Only one test folder per project in platformio.ini (tests/native); this run uses tests/pio instead
    environment = {**os.environ, "PLATFORMIO_TEST_DIR": os.path.join(_env.TESTS_DIR, "pio")}
    command = platformio + ["test", "-e", ENVIRONMENTS[platform], "--upload-port", port, "--test-port", port]
    return subprocess.run(command, cwd=_env.ROOT, env=environment).returncode


if __name__ == "__main__":
    sys.exit(main())
