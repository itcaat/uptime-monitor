import contextlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from checks import deliver, observe
from config import ConfigError, parse
from monitor import STATE, run
from report import HISTORY, PAGE

BASE = """checks:
  - id: website
    type: http
    url: https://example.com
"""


def result(ok, at=1):
    return {"ok": bool(ok), "at": at, "ms": 10, "reason": "ok" if ok else "timeout"}


class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(contextlib.chdir(tmp.name))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "TELEGRAM_CHAT_ID": "42",
                    "TELEGRAM_BOT_TOKEN": "secret123",
                    "WEBHOOK_URL": "https://example.com/secret456",
                },
            )
        )

    def test_inheritance(self):
        c = parse(
            "settings: {timeout: 8s, failure_threshold: 2, recovery_threshold: 2}\n"
            + BASE
            + "    recovery_threshold: 1\n"
            "  - {id: port, type: tcp, host: localhost, port: 80, failure_threshold: 1, timeout: 2s}"
        )

        def rules(q):
            return q["timeout"], q["failure_threshold"], q["recovery_threshold"]

        self.assertEqual(list(map(rules, c["checks"])), [("8s", 2, 1), ("2s", 1, 2)])
        self.assertEqual(rules(parse(BASE)["checks"][0]), ("5s", 3, 1))

    def test_bad_config(self):
        for line in [
            "timeout: 0s",
            "timeout: 5",
            "timeout: -1s",
            "timeout: null",
            "failure_threshold: 1.2",
            "expected_status: 301",
            "failure_threshold: 0",
            "oops: true",
            "recovery_threshold: -1",
            "timeout: bad",
            "id: again",
        ]:
            with self.subTest(line=line), self.assertRaises(ConfigError):
                parse(BASE + "    " + line)
        with self.assertRaises(ConfigError):
            parse(BASE + "  - {id: website, type: tcp, host: test, port: 42}")

    def cycles(self, config, sequence):
        codes = []
        writes = []
        for i, ok in enumerate(sequence, 1):
            before = STATE.read_bytes() if STATE.exists() else None
            with patch("monitor.observe", return_value=result(ok, i)):
                codes.append(run(config))
            if STATE.read_bytes() != before:
                writes.append(i)
        return codes, writes

    def test_modes(self):
        for mode, expected in [
            ("incident", [0, 0, 1, 0, 0]),
            ("unhealthy", [0, 0, 1, 1, 0]),
            ("never", [0] * 5),
        ]:
            config = parse("settings: {fail_on: " + mode + "}\n" + BASE)
            self.assertEqual(self.cycles(config, [0, 0, 0, 0, 1])[0], expected)

    @patch("monitor.deliver", return_value=(1, "accepted"))
    def test_timeline(self, post):
        config = parse(BASE + "notifications: {telegram: {enabled: true}}")
        self.cycles(config, [1])
        codes, writes = self.cycles(config, [1, 0, 0, 0, 0, 1])
        self.assertEqual(codes, [0, 0, 0, 1, 0, 0])
        self.assertEqual(writes, [2, 3, 4, 6])
        self.assertEqual(
            [x.args[1].split()[2] for x in post.call_args_list],
            ["1970-01-01T00:00:04Z", "1970-01-01T00:00:06Z"],
        )
        self.cycles(config, [1, 1])
        self.assertEqual(
            [x.args[1].split()[1] for x in post.call_args_list], ["DOWN", "UP"]
        )

    def test_recovery(self):
        config = parse(BASE + "    recovery_threshold: 2")
        self.cycles(config, [0, 0, 0])
        self.assertEqual(self.cycles(config, [1, 0, 0, 1, 1])[1], [1, 2, 4, 5])

    def test_broken_state(self):
        STATE.parent.mkdir()
        STATE.write_text("{")
        with self.assertRaises(ValueError), patch("monitor.observe") as probe:
            run(parse(BASE))
        probe.assert_not_called()
        self.assertEqual(STATE.read_text(), "{")

    @patch("checks.time.sleep")
    def test_retry(self, _):
        for values, expected in [
            ([500, 429, 204], (3, "accepted")),
            ([403], (1, "rejected")),
            ([503] * 3, (3, "rejected")),
        ]:
            with patch("checks.request", side_effect=[(v, None) for v in values]):
                self.assertEqual(deliver("telegram", "test"), expected)

    @patch("checks.time.sleep")
    def test_delivery_isolation(self, _):
        c = parse(
            BASE + "    failure_threshold: 1\nnotifications: "
            "{telegram: {enabled: true}, webhook: {enabled: true}}"
        )
        with patch(
            "checks.request", side_effect=[TimeoutError()] * 3 + [(200, None)]
        ) as post:
            self.assertEqual(self.cycles(c, [0, 0])[0], [3, 0])
        self.assertEqual(post.call_count, 4)
        self.assertIn("webhook accepted attempts=1", self.output.getvalue())
        self.assertIn("telegram unknown attempts=3", self.output.getvalue())
        self.assertNotIn("secret", self.output.getvalue() + STATE.read_text())

    def test_failed_save_stops_delivery(self):
        with (
            patch("monitor.observe", return_value=result(False)),
            patch("monitor.save", side_effect=OSError()),
            patch("monitor.deliver") as post,
        ):
            with self.assertRaises(OSError):
                run(
                    parse(
                        BASE
                        + "    failure_threshold: 1\nnotifications: {telegram: {enabled: true}}"
                    )
                )
            post.assert_not_called()

    def test_report(self):
        c = parse(
            BASE + "    public: true\n    name: '</script><img src=x>'\n"
            "  - {id: private_check, type: tcp, host: secret.local, port: 42}\n"
            "report: {enabled: true}"
        )
        for ok in [1, 1, 1, 0]:
            with patch("monitor.observe", return_value=result(ok, int(time.time()))):
                run(c)
        points = json.loads(HISTORY.read_text())["website"]["points"]
        self.assertEqual(sum(p[2] for p in points) / len(points), 0.75)
        for word in ["secret.local", "private_check", "example.com", "<img src=x>"]:
            self.assertNotIn(word, PAGE.read_text() + HISTORY.read_text())
        c["checks"][0]["public"] = False
        self.cycles(c, [1])
        self.assertEqual(json.loads(HISTORY.read_text()), {})
        self.assertNotIn("src=x", PAGE.read_text())

    def test_loopback(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                locations = {
                    "/": "/ok",
                    "/loop": "/loop",
                    "/away": "https://example.invalid",
                }
                if self.path == "/slow":
                    time.sleep(0.15)
                    return
                self.send_response(302 if self.path in locations else 200)
                if self.path in locations:
                    self.send_header("Location", locations[self.path])
                self.end_headers()

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            q = parse(BASE)["checks"][0]
            try:
                for path, want in [
                    ("/", "HTTP 200"),
                    ("/loop", "redirect loop"),
                    ("/away", "redirect not allowed"),
                    ("/slow", "timeout"),
                ]:
                    q["url"] = f"http://127.0.0.1:{server.server_port}{path}"
                    q["timeout"] = "50ms" if path == "/slow" else "1s"
                    self.assertEqual(observe(q)["reason"], want)
                q.update(
                    type="tcp", host="127.0.0.1", port=server.server_port, timeout="1s"
                )
                self.assertTrue(observe(q)["ok"])
            finally:
                server.shutdown()
        self.assertFalse(observe(q)["ok"])


if __name__ == "__main__":
    unittest.main()
