"""
Collects the result of every build and prints them as a table at the end of the run. The table is also saved to
.test-output/build_report.md (ignored by git).
"""

import os

import pytest

from helpers import ROOT

REPORT_FILE = os.path.join(ROOT, ".test-output", "build_report.md")
RESULTS = pytest.StashKey[list]()


def pytest_addoption(parser):
    parser.addoption("--dev", action="store_true", help="Also build the test environment of every combination")


def pytest_configure(config):
    config.stash[RESULTS] = []


@pytest.fixture
def build_results(request):
    """ Returns the list the builds add their results to """
    return request.config.stash[RESULTS]


def pytest_terminal_summary(terminalreporter, config):
    """ Prints the table of the builds and saves it to REPORT_FILE """
    results = config.stash.get(RESULTS, [])

    if not results:
        return

    lines = ["| Environment | Build | Version | Firmware | Flash | RAM | File system | Time |",
             "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r['environment']} | {r['kind']} | {r['version']} | {r['firmware']} | {r['flash']} | {r['ram']} "
              f"| {r['filesystem']} | {r.get('seconds', 0):.0f} s |" for r in results]

    os.makedirs(os.path.dirname(REPORT_FILE), exist_ok=True)

    with open(REPORT_FILE, "w", encoding="utf8") as file:
        file.write("\n".join(lines) + "\n")

    terminalreporter.section("Builds")

    for line in lines:
        terminalreporter.write_line(line)

    terminalreporter.write_line("Saved to " + REPORT_FILE)
