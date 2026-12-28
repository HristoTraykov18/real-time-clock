"""
Runs the PC tests stage by stage (setup and, on request, build) and prints a summary. Before the first stage it
checks the environment through _env.py.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

import _env

STAGES = ("setup", "build")  # Folders under tests/; build runs only with --builds


def parse_arguments():
    parser = argparse.ArgumentParser(description="Runs the PC tests of the clock.")
    parser.add_argument("--only", help="Comma-separated stages to run: " + ", ".join(STAGES))
    parser.add_argument("--builds", action="store_true", help="Also run the build stage (long; GitHub Actions runs it)")
    parser.add_argument("--dev", action="store_true",
                        help="Build stage: also build the test environments (production builds only by default)")
    parser.add_argument("--yes", action="store_true", help="Install missing packages without asking")
    parser.add_argument("pytest_args", nargs="*", help="Extra pytest arguments, after --")
    arguments = parser.parse_args()

    if arguments.only:
        arguments.stages = [stage.strip() for stage in arguments.only.split(",") if stage.strip()]
        unknown = [stage for stage in arguments.stages if stage not in STAGES]

        if unknown:
            parser.error("unknown stage: " + ", ".join(unknown))
    else:
        arguments.stages = [stage for stage in STAGES if stage != "build" or arguments.builds]

    if arguments.dev and "build" not in arguments.stages:
        parser.error("--dev needs the build stage (--builds, or build in --only)")

    return arguments


def needs(arguments):
    """ Lists the system tools the chosen stages need """
    tools = []

    if "setup" in arguments.stages:
        tools += ["tkinter", "display"]

    if "build" in arguments.stages:
        tools += ["tkinter", "platformio"]

    return tools


def stage_command(stage, arguments):
    """ Builds the pytest command of a stage """
    command = [sys.executable, "-m", "pytest", os.path.join(_env.TESTS_DIR, stage)] + arguments.pytest_args

    if stage == "build":
        command.append("-v")  # One line per build as it finishes: a build takes minutes

        if arguments.dev:
            command.append("--dev")

    # Tk needs a display; xvfb-run gives the window a virtual one
    if stage == "setup" and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        command = [shutil.which("xvfb-run"), "-a"] + command

    return command


def main():
    arguments = parse_arguments()
    _env.prepare(arguments.yes, tools=needs(arguments))
    results = []

    for stage in arguments.stages:
        print(f"\n===== {stage} =====", flush=True)
        started = time.time()
        code = subprocess.run(stage_command(stage, arguments), cwd=_env.ROOT).returncode
        results.append((stage, code == 0, time.time() - started))

    print("\n===== Summary =====")

    for stage, passed, seconds in results:
        print(f"{'PASS' if passed else 'FAIL'}  {stage:<5} {seconds:6.1f} s")

    return 0 if all(passed for _, passed, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
