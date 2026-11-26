"""
Fixtures and command-line options shared by all pytest tests (pytest loads this file by itself).
"""

import os

import pytest

from helpers import BROWSER_CHOICES, OUTPUT_DIR, copy_repository


def pytest_addoption(parser):
    parser.addoption("--browser", default="chromium", choices=BROWSER_CHOICES,
                     help="Browser engine for the browser tests (all = chromium, firefox and webkit)")
    parser.addoption("--headed", action="store_true", help="Show the browser window (for debugging)")


@pytest.fixture(scope="session")
def output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return OUTPUT_DIR


@pytest.fixture(scope="session")
def repo_copy(tmp_path_factory):
    """ A copy of the repository (see helpers.copy_repository) """
    return copy_repository(str(tmp_path_factory.mktemp("repo") / "real-time-clock"))
