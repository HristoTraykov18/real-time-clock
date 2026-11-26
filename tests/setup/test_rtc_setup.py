"""
Tests of rtc_setup: the file system and firmware preparation (creds.txt, version label, version_log.txt) and the
launcher window. They work on a copy of the repository, so the real one is never changed.
"""

import importlib.machinery
import importlib.util
import os
import re
import shutil
import sys

import pytest

from helpers import copy_repository

SEPARATOR = "===================="


@pytest.fixture(scope="module")
def setup_copy(tmp_path_factory):
    """ (rtc_setup_utils, rtc_setup) imported from a repository copy, with the working folder set to the copy """
    copy = copy_repository(str(tmp_path_factory.mktemp("setup") / "real-time-clock"))
    previous_dir = os.getcwd()
    os.chdir(copy)  # rtc_setup reads the project files relative to the working folder
    sys.path.insert(0, copy)
    sys.modules.pop("rtc_setup_utils", None)

    import rtc_setup_utils as utils
    loader = importlib.machinery.SourceFileLoader("rtc_setup", os.path.join(copy, "rtc_setup.pyw"))
    setup = importlib.util.module_from_spec(importlib.util.spec_from_loader("rtc_setup", loader))
    loader.exec_module(setup)

    yield utils, setup

    os.chdir(previous_dir)
    sys.path.remove(copy)
    sys.modules.pop("rtc_setup_utils", None)


@pytest.fixture(scope="module")
def creds_path(setup_copy):
    utils, _ = setup_copy
    return os.path.join(utils.CompileFolder.COMPILE_FOLDER, "data", "creds.txt")


# ---- CompileFolder: creds.txt ----

def test_creds_written(setup_copy, creds_path):
    utils, _ = setup_copy
    report = utils.CompileFolder(platform="esp32", modules=[], timezone=2, network=("Home Wi-Fi", "secret123")).prepare_filesystem()
    data = open(creds_path, "rb").read()
    # The same layout is read by the native test of loadNetworkInfo() (tests/native/test_network, test 11)
    assert data == b"Home Wi-Fi\nsecret123\nfalse", "SSID, password, hidden flag, no line break at the end"
    assert 'Network info for "Home Wi-Fi" written to creds.txt' in report, report
    assert report[-1] == "Webpage files optimized and compressed" and os.path.exists(creds_path[:-9] + "body.html.gz")


def test_creds_utf8_open_network(setup_copy, creds_path):
    utils, _ = setup_copy
    utils.CompileFolder(platform="esp32", modules=[], timezone=2, network=("Дом", "")).prepare_filesystem()
    assert open(creds_path, "rb").read() == "Дом\n\nfalse".encode("utf8")


def test_no_creds_without_network_info(setup_copy, creds_path):
    utils, _ = setup_copy
    report = utils.CompileFolder(platform="esp32", modules=[], timezone=2).prepare_filesystem()
    assert not os.path.exists(creds_path) and not any("creds" in line for line in report), "data folder is rebuilt"


# ---- Version label, CURRENT_VERSION, version_log.txt ----

def _version():
    return open("version_log.txt", encoding="utf-8-sig").readline().strip()


@pytest.mark.parametrize("platform, modules, production, suffix", [
    ("esp8266", [], False, "-p1n"), ("esp32", [], True, "-p2n"), ("esp32", ["Brightness", "GPS", "Temperature"], True, "-p2btg"),
    ("esp8266", ["Brightness", "Temperature"], False, "-p1bt"), ("esp32", ["GPS", "Base"], True, "-p2ga1"),
    ("esp32", ["Extended"], True, "-p2a2"), ("esp32", ["Brightness", "GPS", "Temperature", "Extended"], False, "-p2btga2"),
])
def test_version_label(setup_copy, platform, modules, production, suffix):
    utils, _ = setup_copy
    entries = [utils.MODULES.get(name) or utils.AUDIO_VERSIONS[name] for name in modules]
    label = utils.CompileFolder(platform=platform, modules=entries, timezone=2, production=production).version_label
    assert label == _version() + suffix


def test_current_version_written_to_copy(setup_copy):
    utils, _ = setup_copy
    modules = [utils.MODULES[name] for name in ("Brightness", "GPS", "Temperature")]
    report = utils.CompileFolder(platform="esp32", modules=modules, timezone=2, production=True, clock_id=7).prepare_firmware()
    header = open(os.path.join(utils.CompileFolder.COMPILE_FOLDER, "include", "Globals.h"), encoding="utf8").read()
    label = _version() + "-p2btg"
    assert f'CURRENT_VERSION = "{label}";' in header and f"Version {label}" in str(report), report
    assert 'CURRENT_VERSION = "dev";' in open(os.path.join("include", "Globals.h"), encoding="utf8").read(), \
        'the repository Globals.h keeps "dev"'


def _bad_log_entries(text):
    """ Entries: version, 1-3 lines with one sentence each (30 words in all), separator; one empty line between entries """
    bad = []

    for entry in text.split(SEPARATOR + "\n\n"):
        lines = entry.rstrip("\n").split("\n")

        if lines[-1] == SEPARATOR:
            lines = lines[:-1]

        version, sentences = lines[0], lines[1:]

        if not (re.fullmatch(r"\d+\.\d+\.\d+", version) and 1 <= len(sentences) <= 3
                and sum(len(sentence.split()) for sentence in sentences) <= 30
                and all(re.fullmatch(r"[^.!?]*(?:[.!?](?!\s)[^.!?]*)*[.!?]", sentence) for sentence in sentences)):
            bad.append(lines)

    return bad


def test_version_log_format():
    text = open("version_log.txt", encoding="utf8", newline=None).read()
    assert not _bad_log_entries(text)
    assert text.endswith(SEPARATOR + "\n") and not text.endswith("\n\n"), "no empty line after the last entry"
    assert "\n\n0.4.0\n" in text, "0.4.0 (first version in the repository) is in the log"


def test_version_log_errors(setup_copy):
    utils, _ = setup_copy
    version = _version()
    shutil.copy("version_log.txt", "version_log.bak")

    try:
        open("version_log.txt", "w", encoding="utf-8-sig").write(version + "\nBOM test.\n" + SEPARATOR + "\n")
        assert utils.read_version() == version, "a BOM before the version is skipped"

        for bad in ("4.2\n", ""):  # Malformed first line, empty file
            open("version_log.txt", "w", encoding="utf8").write(bad)

            with pytest.raises(ValueError, match="version_log.txt"):
                utils.read_version()

        os.remove("version_log.txt")

        with pytest.raises(ValueError, match="not found"):
            utils.CompileFolder(platform="esp32", modules=[], timezone=2).prepare_firmware()
    finally:
        shutil.move("version_log.bak", "version_log.txt")


# ---- Window (SetupApp) ----

@pytest.fixture(scope="module")
def app(setup_copy):
    _, setup = setup_copy
    window = setup.SetupApp()
    window.root.update()
    yield window
    window.root.destroy()


def test_window_layout(app):
    packed = app.root.pack_slaves()
    captions = []

    for widget in packed:
        try:
            captions.append(widget.cget("text"))
        except Exception:  # Frames have no text
            captions.append(type(widget).__name__)

    fw = captions.index("Build and Upload Firmware")
    assert captions[fw + 1:fw + 4] == ["Include Network Info", "Frame", "Build and Upload File System"], captions
    assert packed[fw + 1].winfo_class() == "TCheckbutton", "ttk checkbox style"
    assert app.is_network_info.get() == 0 and not app.network_frame.winfo_ismapped(), "unticked by default, inputs hidden"
    labels = sorted(w.cget("text") for w in app.network_frame.grid_slaves() if w.winfo_class() == "Label")
    assert labels == ["PASS:", "SSID:"]


def test_test_environments_not_offered(setup_copy):
    _, setup = setup_copy
    names = setup.read_environments()
    assert names and not any(name == "native" or name.startswith("hwtest_") for name in names), names


def test_network_info_toggle_keeps_window_size(app):
    root = app.root
    size = (root.winfo_width(), root.winfo_height())
    app.is_network_info.set(1)
    app.toggle_network_info()
    root.update()
    assert app.network_frame.winfo_ismapped() and (root.winfo_width(), root.winfo_height()) == size
    app.is_network_info.set(0)
    app.toggle_network_info()
    root.update()
    assert not app.network_frame.winfo_ismapped() and (root.winfo_width(), root.winfo_height()) == size


def test_network_info_ignored_when_unticked_or_blank(app):
    app.network_ssid.set("Home")
    app.is_network_info.set(0)
    assert app.network_info() is None
    app.is_network_info.set(1)
    app.network_ssid.set("   ")
    assert app.network_info() is None and app.network_info_error() == ""


@pytest.mark.parametrize("ssid, password, expected", [
    ("Home", "", ""), ("Home", "12345678", ""), ("Home", "a" * 64, ""), ("x" * 32, "secret123", ""),
    ("x" * 33, "secret123", "longer than 32"), ("ж" * 17, "secret123", "longer than 32"),
    ("Home", "1234567", "8 to 64"), ("Home", "a" * 65, "8 to 64"), ("Home\nX", "secret123", "line breaks"),
])
def test_network_info_validation(app, ssid, password, expected):
    app.is_network_info.set(1)
    app.network_ssid.set(ssid)
    app.network_password.set(password)
    error = app.network_info_error()
    assert (expected in error) if expected else error == "", error


@pytest.fixture
def run_fs(app, setup_copy, monkeypatch):
    """ Run the file system build of the window with the terminal replaced; returns (copies, message, error) """
    utils, _ = setup_copy
    captured = []
    monkeypatch.setattr(app, "launch_terminal_task", lambda title, steps: captured.append((title, steps)) or True)

    def run(production, ssid, password="secret123"):
        captured.clear()
        app.is_production_setup.set(1 if production else 0)
        app.network_ssid.set(ssid)
        app.network_password.set(password)
        app.run_build_and_upload("File system build and upload", utils.CompileFolder.prepare_filesystem, ("buildfs",), ("uploadfs",))
        copies = [pair for step in captured[0][1] if "copy" in step for pair in step["copy"]] if captured else None
        return copies, app.status.success_message, app.status.error_label.cget("text")

    run.captured = captured
    return run


def test_production_fs_with_creds(app, run_fs, creds_path):
    app.is_network_info.set(1)
    copies, message, _ = run_fs(True, "Home Wi-Fi")
    assert copies and len(copies) == 1, copies
    assert copies[0][0].endswith(os.path.join("esp32_only", "littlefs.bin")), copies
    assert copies[0][1].endswith(os.path.join("update", "FS_with_creds.bin")), copies
    assert "update/FS_with_creds.bin" in message and os.path.exists(creds_path)


def test_production_fs_without_creds(app, run_fs, creds_path):
    app.is_network_info.set(1)
    copies, _, _ = run_fs(True, "")
    assert copies and copies[0][1].endswith(os.path.join("update", "FS.bin")) and not os.path.exists(creds_path), "SSID empty"
    app.is_network_info.set(0)
    copies, _, _ = run_fs(True, "Home Wi-Fi")
    assert copies and copies[0][1].endswith(os.path.join("update", "FS.bin")) and not os.path.exists(creds_path), "unticked"


def test_test_environment_fs_with_creds(app, run_fs, creds_path):
    app.is_network_info.set(1)
    copies, _, _ = run_fs(False, "Home Wi-Fi")
    assert copies == [] and os.path.exists(creds_path), "no copy to update/, creds.txt written"


def test_invalid_network_info_stops_build(app, run_fs, setup_copy):
    utils, _ = setup_copy
    app.is_network_info.set(1)
    copies, _, error = run_fs(True, "Home", "short")
    assert copies is None and "8 to 64" in error, "red message, no terminal"

    app.is_production_setup.set(0)
    app.run_build_and_upload("Firmware build and upload", utils.CompileFolder.prepare_firmware, (), ("upload",))
    assert run_fs.captured, "the firmware build ignores the network inputs: " + app.status.error_label.cget("text")
