"""One monitoring cycle. Run from the repository root."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from checks import deliver, observe
from config import ConfigError, parse
from report import demo, render, save

STATE = Path("data/state.json")


def fingerprint(check, keys):
    values = [check.get(k) for k in keys]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def read_state():
    if not STATE.exists():
        return {}
    states = json.loads(STATE.read_text())
    if not isinstance(states, dict) or not states:
        raise ConfigError("invalid state")
    for s in states.values():
        if (
            not isinstance(s, dict)
            or any(type(s.get(k)) is not int or s[k] < 0 for k in ("count", "since"))
            or any(
                not isinstance(s.get(k), str) or len(s[k]) != 64
                for k in ("key", "policy")
            )
        ):
            raise ConfigError("invalid state entry")
    return states


def advance(check, previous, result):
    key = fingerprint(check, ("type", "url", "host", "port", "expected_status"))
    policy = fingerprint(check, ("timeout", "failure_threshold", "recovery_threshold"))
    state = {"key": key, "policy": policy, "count": 0, "since": 0}
    if previous.get("key") == key:
        state.update(count=previous["count"], since=previous["since"])
    down = bool(state["since"])
    if result["ok"] != down:
        state["count"] = 0
        return state, None
    state["count"] += 1
    threshold = check["recovery_threshold" if down else "failure_threshold"]
    if state["count"] < threshold:
        return state, None
    state.update(count=0, since=0 if down else result["at"])
    return state, "UP" if down else "DOWN"


def run(config, persist=False):
    old = read_state()
    states, results, events = {}, {}, []
    mode = config["settings"]["fail_on"]
    code = 0
    for check in config["checks"]:
        uid = check["id"]
        result = results[uid] = observe(check)
        state, event = advance(check, old.get(uid, {}), result)
        states[uid] = state
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(result["at"]))
        print(
            timestamp,
            uid,
            str(result["ms"]) + "ms",
            result["reason"],
            "incident=" + str(bool(state["since"])),
            "count=" + str(state["count"]),
        )
        if event:
            events.append(f"{uid} {event} {timestamp} {result['reason']}")
        if (mode == "incident" and event == "DOWN") or (
            mode == "unhealthy" and state["since"]
        ):
            code = 1

    if states != old:
        save(STATE, states)
        if persist:
            subprocess.run(["bash", "scripts/save.sh"], check=True)

    for message in events:
        print(message)
        for channel, options in config["notifications"].items():
            if options.get("enabled"):
                attempts, outcome = deliver(channel, message)
                print(channel, outcome, f"attempts={attempts}")
                if outcome != "accepted":
                    code = 3

    if config["report"]["enabled"]:
        if os.getenv("HISTORY_UNAVAILABLE") == "true":
            raise ConfigError("report history unavailable")
        render(config, states, results)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="render synthetic report only"
    )
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument(
        "--persist", action="store_true", help="commit changes in Actions worktree"
    )
    args = parser.parse_args()
    try:
        if args.demo:
            demo()
            print("Synthetic data: public/index.html")
            return 0
        return run(parse(args.config.read_text()), args.persist)
    except ConfigError as exc:
        print(exc)
    except (
        OSError,
        ValueError,
        subprocess.SubprocessError,
        KeyError,
        TypeError,
    ) as exc:
        print("Monitor error:", type(exc).__name__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
