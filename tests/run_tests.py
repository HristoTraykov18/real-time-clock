"""
Runs the PC tests stage by stage (native, setup, web and, on request, build) and prints a summary. Before the
first stage it checks the environment through _env.py.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

import _env

STAGES = ("native", "setup", "web", "build")  # Folders under tests/; build runs only with --builds


def parse_arguments():
    parser = argparse.ArgumentParser(description="Runs the PC tests of the clock.")
    parser.add_argument("--only", help="Comma-separated stages to run: " + ", ".join(STAGES))
    parser.add_argument("--builds", action="store_true", help="Also run the build stage (long; GitHub Actions runs it)")
    parser.add_argument("--browser", default="chromium", choices=("chromium", "firefox", "webkit", "all"),
                        help="Browser engine for the web stage (default chromium)")
    parser.add_argument("--headed", action="store_true", help="Show the browser window (for debugging)")
    parser.add_argument("--yes", action="store_true", help="Install missing packages and browsers without asking")
    parser.add_argument("pytest_args", nargs="*", help="Extra pytest arguments, after --")
    arguments = parser.parse_args()

    if arguments.only:
        arguments.stages = [stage.strip() for stage in arguments.only.split(",") if stage.strip()]
        unknown = [stage for stage in arguments.stages if stage not in STAGES]

        if unknown:
            parser.error("unknown stage: " + ", ".join(unknown))
    else:
        arguments.stages = [stage for stage in STAGES if stage != "build" or arguments.builds]

    return arguments


def needs(arguments):
    """ The browsers and system tools the chosen stages need """
    browsers = []
    tools = []

    if "native" in arguments.stages or "build" in arguments.stages:
        tools.append("platformio")

    if "native" in arguments.stages:
        tools.append("compiler")

    if "setup" in arguments.stages:
        tools += ["tkinter", "display"]

    if "web" in arguments.stages:
        browsers = list(_env.BROWSERS) if arguments.browser == "all" else [arguments.browser]

    return browsers, tools


def pytest_command(folder, arguments, browser_options=False):
    command = [sys.executable, "-m", "pytest", os.path.join(_env.TESTS_DIR, folder)]

    if browser_options:
        command += ["--browser", arguments.browser] + (["--headed"] if arguments.headed else [])

    return command + arguments.pytest_args


def stage_command(stage, arguments, platformio):
    if stage == "native":
        return platformio + ["test", "-e", "native"]

    if stage == "setup":
        command = pytest_command("setup", arguments)

        # Tk needs a display; xvfb-run gives the window a virtual one
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            command = [shutil.which("xvfb-run"), "-a"] + command

        return command

    if stage == "web":
        return pytest_command("web", arguments, browser_options=True)

    return pytest_command("build", arguments)


def main():
    arguments = parse_arguments()
    browsers, tools = needs(arguments)
    platformio = _env.prepare(arguments.yes, browsers, tools)
    results = []

    for stage in arguments.stages:
        print(f"\n===== {stage} =====", flush=True)
        started = time.time()
        code = subprocess.run(stage_command(stage, arguments, platformio), cwd=_env.ROOT).returncode
        results.append((stage, code == 0, time.time() - started))

    print("\n===== Summary =====")

    for stage, passed, seconds in results:
        print(f"{'PASS' if passed else 'FAIL'}  {stage:<7} {seconds:6.1f} s")

    failures = os.path.join(_env.ROOT, ".test-output", "web-failures")

    if "web" in arguments.stages and os.path.isdir(failures) and os.listdir(failures):
        print("Screenshots and browser errors of the failed browser tests: " + failures)

    return 0 if all(passed for _, passed, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
