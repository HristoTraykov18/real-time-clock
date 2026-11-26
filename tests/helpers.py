"""
Helpers shared by the tests: copying the repository and building a web page file system with rtc_setup's code.
"""

import os
import shutil
import subprocess
import sys
import textwrap

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS_DIR)
OUTPUT_DIR = os.path.join(ROOT, ".test-output")  # Screenshots and logs of the last run (ignored by git)
BROWSER_CHOICES = ("chromium", "firefox", "webkit", "all")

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


def run_in_copy(copy, code):
    """ Run Python code in a repository copy (rtc_setup_utils is imported from the copy). Returns stdout """
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=copy, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())

    return result.stdout


def build_filesystem(copy, platform, modules, target):
    """
    Build the web page file system of one build with rtc_setup's own code (CompileFolder.prepare_filesystem)
    and copy the result to target. modules are labels of rtc_setup_utils.MODULES
    """
    run_in_copy(copy, f"""
        import shutil, rtc_setup_utils as u
        folder = u.CompileFolder(platform={platform!r}, modules=[u.MODULES[name] for name in {list(modules)!r}], timezone=2)
        folder.prepare_filesystem()
        shutil.rmtree({target!r}, ignore_errors=True)
        shutil.copytree(u.CompileFolder.COMPILE_FOLDER + "/data", {target!r})
    """)

    return target
