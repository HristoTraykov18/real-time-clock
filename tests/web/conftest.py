"""
Fixtures of the browser tests: the page files built by rtc_setup, the mock clock server that serves them, and the
browser engines (every browser test runs once per engine chosen with --browser).
"""

import json
import os
import subprocess
import sys
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

from helpers import BROWSER_CHOICES, build_filesystem

WEB_DIR = os.path.dirname(os.path.abspath(__file__))
FAULT_DEFAULTS = {"script": [], "cut": 0, "stall": 0, "drop": 0, "stall_s": 20, "slow_ms": 0, "serial": False, "seed": 1}


def pytest_generate_tests(metafunc):
    if "browser_name" in metafunc.fixturenames:
        choice = metafunc.config.getoption("--browser")
        names = [name for name in BROWSER_CHOICES if name != "all"] if choice == "all" else [choice]
        metafunc.parametrize("browser_name", names, scope="session")


@pytest.fixture(scope="session")
def filesystem(repo_copy, tmp_path_factory):
    """ File system of an ESP32 build with the Brightness and Temperature modules (the E2E test build) """
    return build_filesystem(repo_copy, "esp32", ["Brightness", "Temperature"], str(tmp_path_factory.mktemp("fs") / "data"))


@pytest.fixture(scope="session")
def page_files(filesystem):
    """ The unpacked page files the browser must end up with, byte for byte """
    names = ("body.html", "mainStyle.css", "mainScript.js", "index.html")
    # newline="" keeps line endings as they are: on Windows rtc_setup writes CRLF, and the browser receives CRLF
    return {name: open(os.path.join(filesystem, name), encoding="utf8", newline="").read() for name in names}


class MockClock:
    """ Client for the mock clock server's control routes (/__state, /__faults, /__requests, /state) """

    def __init__(self, base):
        self.base = base

    def _post(self, route, data):
        body = ("json=" + urllib.request.quote(json.dumps(data))).encode()
        request = urllib.request.Request(self.base + route, data=body,
                                         headers={"Content-Type": "application/x-www-form-urlencoded"})
        urllib.request.urlopen(request).read()

    def set_state(self, **values):
        self._post("__state", values)

    def set_faults(self, **faults):
        self._post("__faults", {**FAULT_DEFAULTS, **faults})

    def state(self):
        return json.loads(urllib.request.urlopen(self.base + "state").read())

    def requests(self):
        return json.loads(urllib.request.urlopen(self.base + "__requests").read())


@pytest.fixture(scope="session")
def mock_clock(filesystem):
    process = subprocess.Popen([sys.executable, os.path.join(WEB_DIR, "mock_server.py"), filesystem, "0"],
                               stdout=subprocess.PIPE, text=True)
    first_line = process.stdout.readline().split()

    if first_line[:1] != ["LISTENING"]:
        process.kill()
        raise RuntimeError("mock_server.py did not start")

    yield MockClock(f"http://127.0.0.1:{first_line[1]}/")
    process.terminate()
    process.wait(timeout=5)


@pytest.fixture(scope="session")
def playwright_instance():
    with sync_playwright() as playwright:
        yield playwright


@pytest.fixture(scope="session")
def browser(playwright_instance, browser_name, request):
    """ Playwright's own build of the engine (never a browser installed on the PC), headless unless --headed """
    engine = getattr(playwright_instance, browser_name)
    instance = engine.launch(headless=not request.config.getoption("--headed"))
    yield instance
    instance.close()
