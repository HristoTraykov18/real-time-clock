"""
Helpers for the browser tests: load the clock page from the mock server and read its state.
"""

import json

LOAD_ERROR = "Грешка при зареждане"
DAY_MS = 24 * 3600 * 1000

# True once the page is loaded and the networks list settled (rows, the empty text or the disconnected state);
# "error" when the loader gave up
_SETTLED = """() => {
  if (document.body.innerText.includes('Грешка при зареждане')) return 'error';
  const loader = document.getElementById('js-network-list-loader');
  const rows = document.getElementById('js-network-list-rows');
  if (!loader || !rows || getComputedStyle(loader).display !== 'none') return null;
  return rows.querySelector('.network-row, .network-list-empty') ||
    getComputedStyle(document.getElementById('js-network-list-disconnected')).display !== 'none' ? 'loaded' : null;
}"""

_PAGE_STATE = """() => {
  const message = document.getElementById('js-network-list-updated');
  return {
    style: [...document.querySelectorAll('style')].map(s => s.textContent).join(''),
    script: [...document.querySelectorAll('body > script')].map(s => s.textContent).join(''),
    rows: [...document.querySelectorAll('#js-network-list-rows .network-row')].map(r => r.dataset.ssid),
    messageShown: !!message && getComputedStyle(message).display !== 'none' && message.offsetParent !== null,
    updatedText: message ? message.textContent : '',
    messageFirst: !!message && message.parentElement.firstElementChild === message,
  };
}"""


def load(page, clock, page_files):
    """
    Load the page with no faults set and wait until it settled. Returns the page state plus: outcome
    ("loaded", "error" or "timeout"), fileRequests (page file requests served), scans (/networks requests during
    the load), exact (injected style and script equal the served files)
    """
    clock.set_faults()
    scans_before = clock.state()["scans"]
    page.goto(clock.base)

    try:
        outcome = page.wait_for_function(_SETTLED, timeout=30000).json_value()
    except Exception:  # Playwright's TimeoutError
        outcome = "timeout"

    page.wait_for_timeout(300)
    info = page.evaluate(_PAGE_STATE)
    info["outcome"] = outcome
    info["fileRequests"] = len(clock.requests())
    info["scans"] = clock.state()["scans"] - scans_before
    info["exact"] = info["style"] == page_files["mainStyle.css"] and info["script"] == page_files["mainScript.js"]

    return info


def stored(page, key):
    """ The page cache entry (localStorage "rtc:<key>"), or None """
    return page.evaluate("k => JSON.parse(localStorage.getItem('rtc:' + k))", key)


def age_entry(page, key, ms):
    """ Move a cache entry's save time ms into the past """
    page.evaluate("""([k, ms]) => {
      const e = JSON.parse(localStorage.getItem('rtc:' + k)); e.time -= ms; localStorage.setItem('rtc:' + k, JSON.stringify(e));
    }""", [key, ms])


def close_popups(page):
    page.evaluate("() => document.querySelectorAll('.show-popup').forEach(p => p.classList.remove('show-popup'))")


def updated_text(page, ms):
    """ "Последно обновяване: dd.mm.YYYY HH:MM" for a time in ms, in the browser's time zone (as the page writes it) """
    return page.evaluate("""ms => {
      const d = new Date(ms), p = n => String(n).padStart(2, '0');
      return `Последно обновяване: ${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
    }""", ms)


def collect_errors(page):
    """ A list that fills with the page's uncaught errors """
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    return errors


def describe(value):
    return json.dumps(value, ensure_ascii=False, default=str)[:500]
