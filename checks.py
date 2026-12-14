"""One bounded observation per target, independent of notification delivery."""

import http.client
import json
import os
import signal
import socket
import ssl
import time
from contextlib import contextmanager
from urllib.parse import urljoin, urlsplit, urlunsplit

from config import REDIRECTS, duration


@contextmanager
def deadline(seconds):
    # The CLI runs sequentially in the main thread on Linux/macOS.
    # Socket timeouts alone do not bound DNS or a chain of redirects.
    def expired(*_):
        raise TimeoutError()

    prev = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, max(seconds, 0.000001))
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, prev)


def request(url, timeout, body=None):
    u = urlsplit(url)
    connection = (
        http.client.HTTPSConnection
        if u.scheme == "https"
        else http.client.HTTPConnection
    )
    conn = connection(u.hostname, u.port, timeout=timeout)
    try:
        path = urlunsplit(("", "", u.path or "/", u.query, ""))
        if body is None:
            conn.request("GET", path)
        else:
            conn.request(
                "POST",
                path,
                json.dumps(body).encode(),
                {"Content-Type": "application/json"},
            )
        response = conn.getresponse()
        return response.status, response.getheader("Location")
    finally:
        conn.close()


def http_check(check, limit):
    url = check["url"]
    seen = set()
    for hop in range(6):
        if url in seen:
            return False, "redirect loop"
        seen.add(url)
        status, location = request(url, limit)
        if status not in REDIRECTS:
            expected = check["expected_status"]
            if status != expected:
                return False, f"HTTP {status} expected {expected}"
            return True, f"HTTP {status}"
        if not location:
            return False, "missing Location"
        if hop == 5:
            return False, "redirect limit"
        current = urlsplit(url)
        url = urljoin(url, location)
        target = urlsplit(url)
        if target.netloc.lower() != current.netloc.lower() or target.scheme not in (
            "https",
            current.scheme,
        ):
            return False, "redirect not allowed"


def observe(check):
    start = time.monotonic()
    limit = duration(check["timeout"])
    ok = False
    try:
        with deadline(limit):
            if check["type"] == "tcp":
                with socket.create_connection((check["host"], check["port"]), limit):
                    ok, reason = True, "connected"
            else:
                ok, reason = http_check(check, limit)
    except TimeoutError:
        reason = "timeout"
    except socket.gaierror:
        reason = "DNS"
    except ssl.SSLError:
        reason = "TLS"
    except (ValueError, http.client.InvalidURL):
        reason = "invalid URL or Location"
    except (OSError, http.client.HTTPException):
        reason = "connection error"
    return {
        "ok": ok,
        "reason": reason,
        "at": int(time.time()),
        "ms": round((time.monotonic() - start) * 1000),
    }


def deliver(channel, message):
    payload = {"text": message}
    if channel == "telegram":
        endpoint = (
            "https://api.telegram.org/bot"
            + os.environ["TELEGRAM_BOT_TOKEN"]
            + "/sendMessage"
        )
        payload["chat_id"] = os.environ["TELEGRAM_CHAT_ID"]
    else:
        endpoint = os.environ["WEBHOOK_URL"]
    lost = False
    for attempt in range(1, 4):
        try:
            with deadline(8):
                status, _ = request(endpoint, 8, payload)
            if 200 <= status < 300:
                return attempt, "accepted"
            if status not in (408, 429) and status < 500:
                break
        except (OSError, http.client.HTTPException, ValueError):
            lost = True
        if attempt < 3:
            time.sleep(attempt)
    return attempt, "unknown" if lost else "rejected"
