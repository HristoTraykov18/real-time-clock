"""
Fake clock web server for the browser tests. It serves a file system folder built by rtc_setup the way the
firmware does, answers the routes the page uses, and can damage the page file transfers on request so the page
loader can be tested.

usage: python mock_server.py <file system folder> <port; 0 = any free port>
"""

import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

FS_DIR = sys.argv[1]
PORT = int(sys.argv[2])

# What the tests can change through POST /__state, and what they read through GET /state
STATE = {
    "log": [],                                 # Every POST: [path, form fields]
    "boot": "0badf00d",                        # Boot ID sent as the rtcId cookie with "/" ("" = no cookie, older firmware)
    "networks": "Home|-50\nOffice|-70\n",      # Answer of /networks (None = HTTP 500)
    "scans": 0,                                # /networks requests so far
    "fail_post": 0,                            # POST "/" answers 500 while this is above 0
    "no_gz": False,                            # The clock has no packed copies (404; index.html sent unpacked)
    "bad_gz": False,                           # The packed copies are damaged (unpacked bytes served under .gz)
    "index_variant": "",                       # What "/" sent last: "gz" or "plain"
    "info_version": "4.2.1",                   # Version field of /info (None = older firmware without it)
}

# Faults for the page file requests, set through POST /__faults:
#   script   faults for the next requests in order; after that the probabilities below apply
#   cut      headers with the full length, part of the body, then the connection closes
#   stall    like cut, but waits stall_s seconds before closing
#   drop     the connection closes before any answer
#   full     (script only) ignores Range and answers 200 with the whole file
#   badstart (script only) answers a Range request with a 206 that starts one byte late
#   error    (script only) answers 500
#   slow_ms  pause after every 512 bytes
#   serial   one page file request at a time (the clock's web server is synchronous)
FAULTS = {"script": [], "cut": 0.0, "stall": 0.0, "drop": 0.0, "stall_s": 20, "slow_ms": 0, "serial": False, "seed": 1}

PAGE_FILES = {"/body.html", "/mainStyle.css", "/mainScript.js", "/body.html.gz", "/mainStyle.css.gz", "/mainScript.js.gz"}
FILES = {"/": "index.html", "/body.html": "body.html", "/mainStyle.css": "mainStyle.css",
         "/mainScript.js": "mainScript.js", "/settings": "espSettings.xml"}
FILES.update({path + ".gz": name + ".gz" for path, name in FILES.items() if path + ".gz" in PAGE_FILES})

REQUESTS = []  # One entry per page file request, read by the tests through GET /__requests
RNG = random.Random(1)
SERIAL_LOCK = threading.Lock()
FAULT_LOCK = threading.Lock()


def to_int(text):
    """ Arduino String.toInt(): leading digits after spaces and a sign, 0 when there are none """
    text = text.lstrip()
    sign = 1

    if text[:1] in "+-":
        sign = -1 if text[0] == "-" else 1
        text = text[1:]

    digits = ""

    for character in text:
        if not character.isdigit():
            break

        digits += character

    return sign * int(digits) if digits else 0


def next_fault():
    """ The fault for the next page file request """
    with FAULT_LOCK:
        if FAULTS["script"]:
            return FAULTS["script"].pop(0)

        chance = RNG.random()

        for name in ("drop", "cut", "stall"):
            if chance < FAULTS[name]:
                return name

            chance -= FAULTS[name]

        return "none"


def read_file(name):
    with open(os.path.join(FS_DIR, name), "rb") as file:
        return file.read()


class ClockRequestHandler(BaseHTTPRequestHandler):
    """ One instance per request: answers like the clock's web server """

    def log_message(self, *arguments):
        pass  # No console line per request

    def send(self, code, body, content_type="text/plain; charset=utf-8", headers=()):
        data = body.encode() if isinstance(body, str) else body

        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))

            for name, value in headers:
                self.send_header(name, value)

            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The test closed the page while a request was still open

    def do_GET(self):
        path = urlparse(self.path).path
        files = dict(FILES)

        if path in PAGE_FILES:
            if path.endswith(".gz"):
                if STATE["no_gz"]:
                    return self.send(404, "")

                if STATE["bad_gz"]:
                    files[path] = files[path][:-3]

            if FAULTS["serial"]:
                with SERIAL_LOCK:
                    return self.serve_page_file(path, files[path])

            return self.serve_page_file(path, files[path])

        if path == "/":
            return self.serve_index()

        if path == "/neonLogoIcon.ico":
            return self.send(200, read_file("neonLogoIcon.ico"), "image/x-icon", [("Cache-Control", "max-age=2592000")])

        if path in files:
            return self.send(200, read_file(files[path]), "text/html; charset=utf-8")

        if path == "/info":  # Like sendClockInfo()
            fields = ["Home", "50", "192.168.1.50", "AA:BB:CC:DD:EE:FF", "12:34:56"]

            if STATE["info_version"] is not None:
                fields.append(STATE["info_version"])

            return self.send(200, "|".join(fields))

        if path == "/networks":
            STATE["scans"] += 1
            return self.send(500, "") if STATE["networks"] is None else self.send(200, STATE["networks"])

        if path == "/state":
            return self.send(200, json.dumps(STATE, ensure_ascii=False))

        if path == "/__requests":
            return self.send(200, json.dumps(REQUESTS))

        self.send(404, "")

    def serve_index(self):
        """ Like handleWebInterface(): the boot ID cookie, index.html packed when the browser accepts gzip """
        headers = [("Set-Cookie", f"rtcId={STATE['boot']}; Path=/; SameSite=Strict")] if STATE["boot"] else []
        packed = "gzip" in self.headers.get("Accept-Encoding", "") and not STATE["no_gz"] \
            and os.path.exists(os.path.join(FS_DIR, "index.html.gz"))
        STATE["index_variant"] = "gz" if packed else "plain"

        if packed:
            return self.send(200, read_file("index.html.gz"), "text/html", headers + [("Content-Encoding", "gzip")])

        return self.send(200, read_file("index.html"), "text/html; charset=utf-8", headers)

    def serve_page_file(self, path, name):
        """ Same answers as the firmware's streamFileToClient() (Range, 206, 416), damaged by the next fault """
        data = read_file(name)
        size = len(data)
        start, end, partial = 0, size - 1, False
        range_header = self.headers.get("Range")
        entry = {"path": path, "range": range_header, "status": 200, "sent": 0, "fault": "none"}
        REQUESTS.append(entry)

        if range_header is not None:
            equals = range_header.find("=")
            dash = range_header.find("-", equals + 1) if equals > 0 else -1

            if dash > equals:
                start = to_int(range_header[equals + 1:dash])
                end_text = range_header[dash + 1:]

                if end_text:
                    end = to_int(end_text)

                partial = True

            if start >= size or end >= size or start > end or start < 0 or end < 0:
                entry["status"] = 416
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

        fault = next_fault()
        entry["fault"] = fault

        if fault == "full":
            start, end, partial = 0, size - 1, False

        if fault == "badstart" and partial and start + 1 <= end:
            start += 1

        if fault == "drop":
            entry["status"] = 0
            return

        if fault == "error":
            entry["status"] = 500
            return self.send(500, "")

        body = data[start:end + 1]
        entry["status"] = 206 if partial else 200
        self.send_response(entry["status"])
        self.send_header("Accept-Ranges", "bytes")

        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")

        self.send_header("Content-Type", "application/gzip" if path.endswith(".gz") else "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        limit = RNG.randrange(0, len(body)) if fault in ("cut", "stall") else len(body)

        try:
            for offset in range(0, limit, 512):
                piece = body[offset:min(offset + 512, limit)]
                self.wfile.write(piece)
                self.wfile.flush()
                entry["sent"] += len(piece)

                if FAULTS["slow_ms"]:
                    time.sleep(FAULTS["slow_ms"] / 1000)

            if fault == "stall":
                time.sleep(FAULTS["stall_s"])
        except (BrokenPipeError, ConnectionResetError):
            pass

        self.close_connection = True  # A cut transfer must end the connection

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        fields = {key: values[0] for key, values in
                  parse_qs(self.rfile.read(length).decode(), keep_blank_values=True).items()}
        STATE["log"].append([path, fields])

        if path == "/":  # Settings changes of the page
            if STATE["fail_post"]:
                STATE["fail_post"] -= 1
                return self.send(500, "")

            return self.send(200, "OK")

        if path == "/__state":
            STATE.update(json.loads(fields.get("json", "{}")))
            return self.send(200, "")

        if path == "/__faults":
            FAULTS.update(json.loads(fields.get("json", "{}")))
            RNG.seed(FAULTS["seed"])
            REQUESTS.clear()
            return self.send(200, json.dumps(FAULTS))

        self.send(404, "")


server = ThreadingHTTPServer(("127.0.0.1", PORT), ClockRequestHandler)
print(f"LISTENING {server.server_address[1]}", flush=True)  # The tests read the port from this line
server.serve_forever()
