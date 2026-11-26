"""
Checks that everything a test run needs is in place, and installs what can be installed: the Python packages into
.venv and Playwright's browsers into .venv/ms-playwright. System tools that pip cannot provide are only reported.
Used by the test runners.
"""

import importlib.util
import os
import shutil
import subprocess
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS_DIR)
TEST_REQUIREMENTS = os.path.join(TESTS_DIR, "requirements.txt")
BROWSERS = ("chromium", "firefox", "webkit")

sys.path.insert(0, ROOT)

from rtc_setup_utils import (VENV_DIR, find_platformio, install_requirements, missing_requirements,  # noqa: E402
                             running_in_venv, venv_python)

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(VENV_DIR, "ms-playwright"))


def confirm(question, assume_yes):
    """ Ask a yes/no question on the console; --yes and CI answer yes without asking """
    if assume_yes or os.environ.get("CI"):
        print(question + " yes")
        return True

    try:
        return input(question + " [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def fail(message):
    print("\n" + message)
    sys.exit(2)


def ensure_packages(assume_yes):
    """ Install missing packages of tests/requirements.txt into the .venv """
    missing = missing_requirements([TEST_REQUIREMENTS])

    if not missing:
        return

    print("Missing in .venv: " + ", ".join(missing))

    if not confirm("Install them into .venv (not system-wide)?", assume_yes):
        fail("Not installed; the tests cannot run without them.")

    try:
        install_requirements([TEST_REQUIREMENTS])
    except RuntimeError as error:
        fail(str(error))


def restart_in_venv():
    """ Start the running script again from the .venv's interpreter (no-op when already there) """
    if running_in_venv():
        return

    result = subprocess.run([venv_python(), os.path.abspath(sys.argv[0]), *sys.argv[1:]])
    sys.exit(result.returncode)


def missing_browsers(browsers):
    """ Browsers whose Playwright build is not in PLAYWRIGHT_BROWSERS_PATH yet """
    result = subprocess.run([sys.executable, "-m", "playwright", "install", "--dry-run", *browsers],
                            capture_output=True, text=True)
    missing = []
    current = None

    for line in result.stdout.splitlines():
        line = line.strip()

        if line.lower().startswith("browser:"):
            current = line.split(":", 1)[1].strip().split()[0]
        elif line.lower().startswith("install location:") and current:
            location = line.split(":", 1)[1].strip()

            if not os.path.isdir(location):
                missing.append(current)

    # Headless shells are part of the chromium install; report the browser names the user asked for
    return sorted({name for name in browsers if any(entry.startswith(name) for entry in missing)})


def ensure_browsers(browsers, assume_yes):
    missing = missing_browsers(browsers)

    if not missing:
        return

    print("Playwright browsers missing in " + os.environ["PLAYWRIGHT_BROWSERS_PATH"] + ": " + ", ".join(missing))

    if not confirm("Download them there (Playwright's own builds, not the PC's browsers)?", assume_yes):
        fail("Not installed; the browser tests cannot run without them.")

    arguments = [sys.executable, "-m", "playwright", "install", *missing]

    # GitHub's Ubuntu runner also needs the system libraries the browsers use (installed with sudo there)
    if os.environ.get("CI") and sys.platform.startswith("linux"):
        arguments.append("--with-deps")

    if subprocess.run(arguments).returncode != 0:
        fail("Downloading the browsers failed.")


def check_tools(tools):
    """
    System tools pip cannot provide. Returns the PlatformIO command prefix when "platformio" was asked for.
    Stops with an explanation when one is missing
    """
    problems = []
    platformio = None

    if "platformio" in tools:
        platformio = find_platformio()

        if platformio is None:
            problems.append("PlatformIO not found: install the PlatformIO IDE extension in VS Code "
                            "(or put pio on PATH)")

    if "compiler" in tools and not (shutil.which("g++") and shutil.which("gcc")):
        problems.append("No C++ compiler (gcc/g++) on PATH, needed for the native tests: on Windows install "
                        "MinGW-w64 (for example through MSYS2) and add its bin folder to PATH; on Linux "
                        "install g++")

    if "tkinter" in tools and importlib.util.find_spec("tkinter") is None:
        problems.append("Python has no tkinter, needed for the rtc_setup tests: on Linux install python3-tk; on "
                        "Windows reinstall Python with \"tcl/tk and IDLE\" ticked")

    if "display" in tools and sys.platform.startswith("linux") and not os.environ.get("DISPLAY") \
            and not shutil.which("xvfb-run"):
        problems.append("No display and no xvfb-run for the rtc_setup window test: install the xvfb package")

    if problems:
        fail("Missing system tools:\n  - " + "\n  - ".join(problems))

    return platformio


def prepare(assume_yes=False, browsers=(), tools=()):
    """
    Everything a run needs: packages in the .venv (then this script runs again from the .venv), Playwright
    browsers, system tools. Returns the PlatformIO command prefix (or None when it was not asked for)
    """
    ensure_packages(assume_yes)
    restart_in_venv()

    if browsers:
        ensure_browsers(browsers, assume_yes)

    return check_tools(tools)
