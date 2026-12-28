"""
Builds every platform and module combination (GPS included, audio left out) the way rtc_setup does: CompileFolder
prepares the compile folder of a repository copy, then PlatformIO builds the firmware and the file system. Production
builds by default; with --dev the test environment builds as well. Long, so it runs only with run_tests.py --builds
(and in GitHub Actions).
"""

import itertools
import json
import os
import re
import subprocess
import sys
import time

import pytest

from helpers import ROOT, copy_repository

sys.path.insert(0, ROOT)

from rtc_setup_utils import MODULES, PLATFORMS, CompileFolder, find_platformio  # noqa: E402

COMBINATIONS = [(platform, list(modules)) for platform in PLATFORMS.values()
                for count in range(len(MODULES) + 1) for modules in itertools.combinations(MODULES, count)]

# Run inside the repository copy: prepares the compile folder of one build with rtc_setup's own code
PREPARE = """
import json, sys
import rtc_setup_utils as u
folder = u.CompileFolder(platform=sys.argv[1], modules=[u.MODULES[name] for name in json.loads(sys.argv[2])], timezone=2,
                         production=sys.argv[3] == "production")
folder.prepare_firmware()
folder.prepare_filesystem()
print(json.dumps([folder.environment, folder.version_label]))
"""

USAGE = re.compile(r"^(RAM|Flash):\s*\[[^\]]*\]\s*([\d.]+%)", re.MULTILINE)


@pytest.fixture(scope="module")
def build_copy(tmp_path_factory):
    """
    A temporary repository copy shared by the builds; they run one after another in its compile folder. A build cache
    would not help: PlatformIO clears its build folder whenever rtc_build.ini changes, which happens before every build
    """
    return copy_repository(str(tmp_path_factory.mktemp("build") / "real-time-clock"))


@pytest.fixture(scope="module")
def platformio():
    """ Returns the PlatformIO command prefix """
    command = find_platformio()

    if command is None:
        pytest.fail("PlatformIO not found: install the PlatformIO IDE extension in VS Code (or put pio on PATH)")

    return command


def run(command, cwd):
    """ Runs a command; returns whether it succeeded and its output """
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf8", errors="replace")
    return result.returncode == 0, result.stdout + result.stderr


def tail(output, count=40):
    """ Returns the last lines of a build output """
    return "\n".join(output.splitlines()[-count:])


def pytest_generate_tests(metafunc):
    """ Every combination as a production build, and with --dev as a test environment build too """
    if "kind" in metafunc.fixturenames:
        kinds = ["production", "test"] if metafunc.config.getoption("--dev") else ["production"]
        cases = [(platform, modules, kind) for kind in kinds for platform, modules in COMBINATIONS]
        metafunc.parametrize("platform, modules, kind", cases,
                             ids=[f"{platform}-{'-'.join(m.lower() for m in modules) or 'only'}-{kind}"
                                  for platform, modules, kind in cases])


def test_build(build_copy, platformio, build_results, platform, modules, kind):
    """ The firmware and the file system of one combination build """
    started = time.time()
    result = {"environment": f"{platform} + {', '.join(modules) or 'no modules'}", "kind": kind, "version": "-",
              "firmware": "not built", "flash": "-", "ram": "-", "filesystem": "not built"}
    build_results.append(result)

    prepared, output = run([sys.executable, "-c", PREPARE, platform, json.dumps(modules), kind], build_copy)
    result["seconds"] = time.time() - started
    assert prepared, "CompileFolder failed:\n" + tail(output)

    environment, result["version"] = json.loads(output.strip().splitlines()[-1])
    result["environment"] = environment
    command = platformio + ["run", "-d", os.path.join(build_copy, CompileFolder.COMPILE_FOLDER), "-e", environment]

    firmware_built, firmware_output = run(command, build_copy)
    usage = dict(USAGE.findall(firmware_output))
    result.update(firmware="OK" if firmware_built else "FAILED", flash=usage.get("Flash", "-"), ram=usage.get("RAM", "-"))

    filesystem_built, filesystem_output = run(command + ["-t", "buildfs"], build_copy)
    result["filesystem"] = "OK" if filesystem_built else "FAILED"
    result["seconds"] = time.time() - started

    assert firmware_built, f"{environment} ({kind}): firmware build failed\n" + tail(firmware_output)
    assert filesystem_built, f"{environment} ({kind}): file system build failed\n" + tail(filesystem_output)
