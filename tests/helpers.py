"""
Helpers shared by the tests: copying the repository.
"""

import os
import shutil

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS_DIR)

# Folders never copied with the repository: build output, packages, and the user's own build and update files
COPY_IGNORE = shutil.ignore_patterns(".git", ".pio", ".venv", ".test-output", "Real_Time_Clock_Compile", "update",
                                     "__pycache__", "rtc_build*.ini")


def copy_repository(target):
    """
    Copy the repository: rtc_setup works with paths relative to the project root and writes its compile folder
    there, so the tests never touch the real one. The example secrets stand in for a missing rtc_secrets.ini
    """
    shutil.copytree(ROOT, target, ignore=COPY_IGNORE)

    if not os.path.exists(os.path.join(target, "rtc_secrets.ini")):
        shutil.copy(os.path.join(target, "rtc_secrets.example.ini"), os.path.join(target, "rtc_secrets.ini"))

    return target
