"""
Tests of the page itself: the tabs of a build without the audio module, the settings checkboxes and the info panel
version row.
"""

from clockpage import close_popups, collect_errors, describe, load


# ---- Tabs ----

def test_tabs_without_audio(browser, mock_clock, page_files, output_dir):
    mock_clock.set_state(boot="ffff0001", networks="Home|-50\n", no_gz=False, bad_gz=False)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)

    assert load(page, mock_clock, page_files)["outcome"] == "loaded"
    close_popups(page)
    tabs = page.locator(".option-button").count()

    page.click("#js-timer-menu-button")
    page.wait_for_timeout(700)
    timer_active = page.locator("#js-timer-settings").evaluate("e => e.classList.contains('active-content')")
    radius = page.locator("#js-rtc-menu-button").evaluate("e => getComputedStyle(e).borderBottomRightRadius")
    page.screenshot(path=f"{output_dir}/timer_tab_{page.context.browser.browser_type.name}.png")

    page.click("#js-rtc-menu-button")
    page.wait_for_timeout(700)
    rtc_active = page.locator("#js-main-settings").evaluate("e => e.classList.contains('active-content')")

    result = {"tabs": tabs, "timerActive": timer_active, "rtcActive": rtc_active, "radius": radius,
              "audioMarkup": page.locator('[id^="js-audio"]').count()}
    context.close()

    assert result == {"tabs": 2, "timerActive": True, "rtcActive": True, "radius": "30px", "audioMarkup": 0}, result
    assert not errors, errors


# ---- Confirmed checkboxes ----

def test_confirmed_checkboxes(browser, mock_clock, page_files):
    """ toggleCheckbox(): a box changes only after the clock answers HTTP 200 """
    mock_clock.set_state(boot="cccc0001", networks="Home|-50\n", fail_post=0, no_gz=False, bad_gz=False)
    context = browser.new_context()
    page = context.new_page()
    errors = collect_errors(page)
    load(page, mock_clock, page_files)
    page.wait_for_timeout(500)

    def click(element_id, fail_post):
        mock_clock.set_state(log=[], fail_post=1 if fail_post else 0)
        close_popups(page)
        checked = f"() => document.getElementById('{element_id}').checked"
        before = page.evaluate(checked)
        disabled = page.evaluate(f"() => document.getElementById('{element_id}').disabled")
        # Read in the same call as the click: on localhost the answer can arrive before a second call
        during = page.evaluate(f"() => {{ const e = document.getElementById('{element_id}'); e.click(); return e.checked; }}")
        page.wait_for_timeout(600)
        after = page.evaluate(checked)
        log = [entry for entry in mock_clock.state()["log"] if entry[0] == "/"]
        return {"before": before, "during": during, "after": after, "disabled": disabled, "sent": log[-1][1] if log else None}

    def slider():
        return page.evaluate("""() => { const e = document.getElementById('js-brightness-slider-container');
                                        return e.style.opacity + '/' + e.style.pointerEvents; }""")

    c = click("js-daylight-saving", False)
    assert c["during"] == c["before"] and c["after"] == (not c["before"]), "box changes only after the answer: " + describe(c)
    assert c["sent"]["daylightSavingEnabled"] == str(not c["before"]).lower()
    c = click("js-daylight-saving", True)
    assert c["after"] == c["before"] and c["sent"]["daylightSavingEnabled"] == str(not c["before"]).lower(), "clock error: box keeps its state"

    c = click("js-brightness-control", False)
    level = page.evaluate("() => document.getElementById('js-brightness-slider-input').value")
    assert c["after"] == (not c["before"]) and c["sent"]["autoBrightnessControl"] == str(not c["before"]).lower()
    assert c["sent"]["manualBrightnessLevel"] == level and slider() == ("0/none" if c["after"] else "1/all")
    c = click("js-brightness-control", False)
    assert c["after"] == (not c["before"]) and slider() == ("0/none" if c["after"] else "1/all"), "back again"
    slider_before = slider()
    c = click("js-brightness-control", True)
    assert c["after"] == c["before"] and slider() == slider_before, "clock error: box and slider unchanged"

    c = click("js-time-sync-mode", False)
    if c["disabled"]:
        assert c["after"] == c["before"] and not c["sent"], "disabled in this build, nothing sent"
    else:
        assert c["after"] == (not c["before"]) and c["sent"]["timeSyncMode"] == ("gps" if c["before"] else "wifi")

    assert not errors, errors
    context.close()


# ---- Info panel version ----

def _open_info_panel(page):
    close_popups(page)  # The time sync on load shows a status popup over the page
    page.click("#js-info-button")
    page.wait_for_function("() => document.getElementById('js-info-time').innerText !== 'Час: --:--:--'", timeout=10000)
    page.wait_for_timeout(300)


def test_info_panel_version_row(browser, mock_clock, page_files, output_dir):
    mock_clock.set_state(boot="eeee0001", info_version="4.2.1", no_gz=False, bad_gz=False)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    load(page, mock_clock, page_files)
    _open_info_panel(page)
    r = page.evaluate("""() => {
      const rows = [...document.querySelectorAll('#js-info-panel-info .side-panel-row')];
      const version = document.getElementById('js-info-version');
      return { text: version.innerText, belowTime: rows.indexOf(version) === rows.indexOf(document.getElementById('js-info-time')) + 1,
               visible: version.offsetParent !== null };
    }""")
    assert r == {"text": "Версия: 4.2.1", "belowTime": True, "visible": True}, describe(r)
    page.screenshot(path=f"{output_dir}/info_panel_version_{page.context.browser.browser_type.name}.png")
    context.close()


def test_info_panel_version_from_older_firmware(browser, mock_clock, page_files):
    mock_clock.set_state(boot="eeee0002", info_version=None, no_gz=False, bad_gz=False)
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    load(page, mock_clock, page_files)
    _open_info_panel(page)
    assert page.evaluate("() => document.getElementById('js-info-version').innerText") == "Версия: -"
    mock_clock.set_state(info_version="4.2.1")
    context.close()
