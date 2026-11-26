"""
Tests of the page cache: page files saved per clock boot and the saved networks list.
"""

import re
import time

from clockpage import DAY_MS, LOAD_ERROR, age_entry, close_popups, collect_errors, describe, load, stored, updated_text

PAGE_KEYS = ["/body.html", "/mainStyle.css", "/mainScript.js"]


# ---- Page files ----

def test_page_files_cached_per_boot(browser, mock_clock, page_files):
    mock_clock.set_state(boot="aaaa0001", networks="Home|-50\nOffice|-70\n", fail_post=0, no_gz=False, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    errors = collect_errors(page)

    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["fileRequests"] == 3 and r["exact"], "first load downloads the 3 files"
    body = stored(page, "/body.html")
    assert body and body["boot"] == "aaaa0001" and body["data"] == page_files["body.html"], "files cached with the boot ID"

    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["fileRequests"] == 0 and r["exact"], "reload, same boot: no file requests"

    age_entry(page, "/mainScript.js", 30 * DAY_MS + 1000)
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["fileRequests"] == 1 and r["exact"], "mainScript.js older than 30 days: only it is downloaded"

    mock_clock.set_state(boot="aaaa0002")
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["fileRequests"] == 3 and r["exact"], "clock restarted (new boot ID): 3 files again"

    page.evaluate("""() => { const e = JSON.parse(localStorage.getItem('rtc:/body.html')); e.time = Date.now() + 3600000;
                            localStorage.setItem('rtc:/body.html', JSON.stringify(e)); }""")
    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["fileRequests"] == 1, "entry saved in the future (phone clock moved back): downloaded again"

    assert not errors, errors
    context.close()


def test_cut_transfers_cache_complete_files(browser, mock_clock, page_files):
    mock_clock.set_state(boot="aaaa0003", no_gz=False, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    mock_clock.set_faults(script=["cut", "cut", "cut"])
    page.goto(mock_clock.base)
    page.wait_for_selector("#js-timer-menu-button", timeout=60000)
    page.wait_for_timeout(500)

    cached = page.evaluate("keys => keys.map(k => JSON.parse(localStorage.getItem('rtc:' + k)).data)", PAGE_KEYS)
    assert cached == [page_files["body.html"], page_files["mainStyle.css"], page_files["mainScript.js"]]
    context.close()


def test_failed_file_is_not_cached(browser, mock_clock, page_files):
    # Without packed copies, so the error hits an unpacked file (an error on a .gz copy falls back)
    mock_clock.set_state(boot="aaaa0004", no_gz=True, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    mock_clock.set_faults(script=["error"])
    page.goto(mock_clock.base)
    page.wait_for_function(f"() => document.body.innerText.includes('{LOAD_ERROR}')", timeout=30000)
    page.wait_for_timeout(1500)  # The other two downloads finish after the error page is shown

    failed = next(entry["path"] for entry in mock_clock.requests() if entry["fault"] == "error")
    cached = page.evaluate("""keys => keys.map(k => { const e = JSON.parse(localStorage.getItem('rtc:' + k));
                                                      return !!e && e.boot === 'aaaa0004'; })""", PAGE_KEYS)
    assert cached == [key != failed for key in PAGE_KEYS], f"failed {failed}, cached {cached}"

    r = load(page, mock_clock, page_files)
    assert r["outcome"] == "loaded" and r["fileRequests"] == 1 and r["exact"], "next load downloads only the missing file"
    mock_clock.set_state(no_gz=False)
    context.close()


def test_no_cookie_no_cache(browser, mock_clock, page_files):
    """ An older firmware sends no rtcId cookie: nothing is cached, every load downloads """
    mock_clock.set_state(boot="", no_gz=False, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    load(page, mock_clock, page_files)
    r = load(page, mock_clock, page_files)
    keys = page.evaluate("() => Object.keys(localStorage).filter(k => k.startsWith('rtc:')).length")
    assert r["outcome"] == "loaded" and r["fileRequests"] == 3 and keys == 0
    context.close()


# ---- Networks list ----

def test_networks_list_cache_and_update_time(browser, mock_clock, page_files, output_dir):
    mock_clock.set_state(boot="bbbb0001", networks="Home|-50\nOffice|-70\n", no_gz=False, bad_gz=False)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    errors = collect_errors(page)

    r = load(page, mock_clock, page_files)
    entry = stored(page, "networks")
    assert r["scans"] == 1 and r["rows"] == ["Home", "Office"] and r["messageShown"] and r["messageFirst"], describe(r)
    assert entry["data"]["list"] == "Home|-50\nOffice|-70\n" and r["updatedText"] == updated_text(page, entry["data"]["updated"])
    assert re.fullmatch(r"Последно обновяване: \d\d\.\d\d\.\d{4} \d\d:\d\d", r["updatedText"]), r["updatedText"]

    # The saved list keeps the time of its scan: move it 2 hours back and reload
    page.evaluate("""() => { const e = JSON.parse(localStorage.getItem('rtc:networks')); e.data.updated -= 7200000;
                            localStorage.setItem('rtc:networks', JSON.stringify(e)); }""")
    entry = stored(page, "networks")
    r = load(page, mock_clock, page_files)
    assert r["scans"] == 0 and r["rows"] == ["Home", "Office"] and r["messageShown"] and r["messageFirst"], describe(r)
    assert r["updatedText"] == updated_text(page, entry["data"]["updated"]), "saved list shows its scan time"

    top_row = page.locator("#js-network-list-updated").evaluate(
        "e => ({ pe: getComputedStyle(e).pointerEvents, row: e.classList.contains('network-row') })")
    close_popups(page)
    page.evaluate("() => document.getElementById('js-network-list-updated').click()")
    assert top_row == {"pe": "none", "row": False} and page.locator("#js-network-popup-container.show-popup").count() == 0
    page.screenshot(path=f"{output_dir}/saved_network_list_{page.context.browser.browser_type.name}.png")

    # Hidden network on and off: the saved list is used again, no scan
    scans = mock_clock.state()["scans"]
    page.evaluate("""() => { const c = document.getElementsByName('hiddenNetwork')[0];
                            c.checked = true; c.dispatchEvent(new Event('change'));
                            c.checked = false; c.dispatchEvent(new Event('change')); }""")
    page.wait_for_timeout(500)
    assert mock_clock.state()["scans"] == scans, "hidden network unchecked: saved list, no scan"

    # Refresh: scans, replaces the saved list and its time
    mock_clock.set_state(networks="Kitchen|-40\n")
    page.click("#js-network-refresh")
    page.wait_for_function("() => document.querySelector('#js-network-list-rows .network-row')", timeout=10000)
    page.wait_for_timeout(300)
    entry = stored(page, "networks")
    text = page.locator("#js-network-list-updated").inner_text()
    assert entry["data"]["list"] == "Kitchen|-40\n" and time.time() * 1000 - entry["data"]["updated"] < 5000
    assert text == updated_text(page, entry["data"]["updated"])

    # Failed scan: the disconnected state, the saved list stays
    mock_clock.set_state(networks=None)
    page.click("#js-network-refresh")
    page.wait_for_timeout(800)
    disconnected = page.locator("#js-network-list-disconnected").evaluate("e => getComputedStyle(e).display !== 'none'")
    assert disconnected and stored(page, "networks")["data"]["list"] == "Kitchen|-40\n"

    # Empty scan: shown with its time, not saved, the old list is dropped, the next load scans
    mock_clock.set_state(networks="")
    page.click("#js-network-refresh")
    page.wait_for_timeout(800)
    text = page.locator("#js-network-list-updated").inner_text()
    assert page.locator(".network-list-empty").count() == 1 and stored(page, "networks")["data"] is None
    assert text.startswith("Последно обновяване: ")
    mock_clock.set_state(networks="Home|-50\n")
    r = load(page, mock_clock, page_files)
    assert r["scans"] == 1 and r["rows"] == ["Home"], "after an empty scan the next load scans"

    age_entry(page, "networks", DAY_MS + 1000)
    assert load(page, mock_clock, page_files)["scans"] == 1, "saved list older than one day: scanned again"

    mock_clock.set_state(boot="bbbb0002")
    assert load(page, mock_clock, page_files)["scans"] == 1, "clock restarted: scanned again"

    # An entry of the previous page version (text only) is not used
    page.evaluate("""() => { const e = JSON.parse(localStorage.getItem('rtc:networks')); e.data = 'Old|-50\\n';
                            localStorage.setItem('rtc:networks', JSON.stringify(e)); }""")
    r = load(page, mock_clock, page_files)
    assert r["scans"] == 1 and r["rows"] == ["Home"], "old text-only entry: scanned again"

    assert not errors, errors
    context.close()
