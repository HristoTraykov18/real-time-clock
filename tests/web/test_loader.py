"""
Tests of the page loader in index.html: the page must load completely and byte for byte even when the transfers of
its files are cut, dropped, stalled or slow, and the packed (gzip) page files must be used, with a fallback to the
unpacked ones.
"""

import gzip
import re
import urllib.request

import pytest

from clockpage import LOAD_ERROR, collect_errors, describe, load, stored

# ---- Damaged transfers ----

# (name, faults of the mock server, tolerance). A browser can drop bytes it already received when a transfer fails,
# so a resumed request may start before the bytes sent; with a tolerance (the slow "trickle" scenarios) it must
# start at most that many bytes before them
SCENARIOS = [
    ("clean", {}, None),
    ("cut once per file", {"script": ["cut"] * 3}, None),
    ("cut twice per file", {"script": ["cut"] * 6}, None),
    ("trickle, cut twice per file", {"script": ["cut"] * 6, "slow_ms": 5}, 1024),
    ("trickle, random 60% cut, serial", {"cut": 0.6, "slow_ms": 5, "serial": True, "seed": 7}, 1024),
    ("dropped before headers", {"script": ["drop"] * 3}, None),
    ("Range ignored (200)", {"script": ["cut"] * 3 + ["full"] * 3}, None),
    ("wrong 206 start", {"script": ["cut"] * 3 + ["badstart"] * 3}, None),
    *[(f"random 50% cut, 10% drop, serial, seed {seed}", {"cut": 0.5, "drop": 0.1, "serial": True, "seed": seed}, None)
      for seed in range(1, 6)],
    ("slow link, serial (3.4 KB/s)", {"slow_ms": 150, "serial": True}, None),
    ("stall 20 s (client gives up at 15 s)", {"script": ["stall"], "stall_s": 20}, None),
]


def range_errors(requests, tolerance):
    """ Range requests that start beyond the bytes sent for that file (or, with a tolerance, too far before them) """
    errors = []
    sent = {}

    for entry in requests:
        have = sent.get(entry["path"], 0)
        start = 0

        if entry["range"]:
            start = int(re.fullmatch(r"bytes=(\d+)-", entry["range"]).group(1))

            if start > have:
                errors.append(f"{entry['path']} Range {start} beyond the {have} bytes sent")

        if tolerance is not None and have - start > tolerance:
            errors.append(f"{entry['path']} asked from {start}, {have} bytes were sent")

        if entry["status"] == 200:
            sent[entry["path"]] = entry["sent"]  # A full answer replaces everything
        elif entry["status"] == 206 and entry["fault"] == "badstart":
            sent[entry["path"]] = 0  # The loader must start over
        elif entry["status"] == 206:
            sent[entry["path"]] = start + entry["sent"]

    return errors


@pytest.mark.parametrize("name, faults, tolerance", SCENARIOS, ids=[scenario[0] for scenario in SCENARIOS])
def test_loader(browser, mock_clock, page_files, name, faults, tolerance):
    last_id = re.findall(r'id="([^"]+)"', page_files["body.html"])[-1]
    mock_clock.set_state(boot="", no_gz=False, bad_gz=False)  # No cookie: every load downloads the files
    mock_clock.set_faults(**faults)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    errors = collect_errors(page)
    page.goto(mock_clock.base)

    try:
        outcome = page.wait_for_function(
            """([id, text]) => document.getElementById(id) ? 'loaded' : document.body.innerText.includes(text) ? 'error' : null""",
            arg=[last_id, LOAD_ERROR], timeout=120000).json_value()
    except Exception:  # Playwright's TimeoutError
        outcome = "timeout"

    injected = page.evaluate("""() => ({
      style: [...document.querySelectorAll('style')].map(s => s.textContent).join(''),
      script: [...document.querySelectorAll('body > script')].map(s => s.textContent).join(''),
    })""")
    context.close()

    requests = mock_clock.requests()
    report = {"outcome": outcome, "requests": len(requests), "resumed": sum(1 for r in requests if r["range"])}
    assert outcome == "loaded", describe(report)
    assert injected["style"] == page_files["mainStyle.css"] and injected["script"] == page_files["mainScript.js"], \
        "injected style and script differ from the served files"
    assert not range_errors(requests, tolerance), range_errors(requests, tolerance)
    assert not errors, errors


# ---- gzip transport ----

def _get_index(base, headers):
    with urllib.request.urlopen(urllib.request.Request(base, headers=headers)) as response:
        return response.headers.get("Content-Encoding", ""), response.read()


def test_index_html_transport(mock_clock, filesystem, page_files):
    encoding, body = _get_index(mock_clock.base, {"Accept-Encoding": "gzip, deflate"})
    assert encoding == "gzip" and gzip.decompress(body).decode() == page_files["index.html"], "packed for gzip requests"
    encoding, body = _get_index(mock_clock.base, {"Accept-Encoding": "identity"})
    assert encoding == "" and body.decode() == page_files["index.html"], "unpacked otherwise"
    assert "\n" not in page_files["index.html"], "built index.html is one line"

    for name in ("index.html", "body.html", "mainScript.js", "mainStyle.css"):
        with open(f"{filesystem}/{name}.gz", "rb") as packed, open(f"{filesystem}/{name}", "rb") as plain:
            assert gzip.decompress(packed.read()) == plain.read(), f"{name}.gz unpacks to {name}"


def _served_paths(clock):
    return sorted(entry["path"] for entry in clock.requests())


def test_packed_files_used_and_cached_unpacked(browser, mock_clock, page_files):
    mock_clock.set_state(boot="dddd0001", no_gz=False, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["exact"]
    assert _served_paths(mock_clock) == ["/body.html.gz", "/mainScript.js.gz", "/mainStyle.css.gz"]
    assert mock_clock.state()["index_variant"] == "gz"
    assert stored(page, "/body.html")["data"] == page_files["body.html"], "unpacked text is cached"
    context.close()


def test_fallback_without_decompression_stream(browser, mock_clock, page_files):
    mock_clock.set_state(boot="dddd0002", no_gz=False, bad_gz=False)
    context = browser.new_context()
    context.add_init_script("delete window.DecompressionStream;")
    page = context.new_page()
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["exact"]
    assert _served_paths(mock_clock) == ["/body.html", "/mainScript.js", "/mainStyle.css"]
    context.close()


def test_fallback_without_packed_copies(browser, mock_clock, page_files):
    mock_clock.set_state(boot="dddd0003", no_gz=True, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["exact"]
    assert _served_paths(mock_clock) == ["/body.html", "/mainScript.js", "/mainStyle.css"]
    assert mock_clock.state()["index_variant"] == "plain"
    mock_clock.set_state(no_gz=False)
    context.close()


def test_fallback_with_damaged_packed_copies(browser, mock_clock, page_files):
    mock_clock.set_state(boot="dddd0004", no_gz=False, bad_gz=True)
    context = browser.new_context()
    page = context.new_page()
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["exact"]
    assert _served_paths(mock_clock) == ["/body.html", "/body.html.gz", "/mainScript.js", "/mainScript.js.gz",
                                          "/mainStyle.css", "/mainStyle.css.gz"]
    mock_clock.set_state(bad_gz=False)
    context.close()
