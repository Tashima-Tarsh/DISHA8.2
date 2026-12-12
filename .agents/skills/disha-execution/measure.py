"""Aggregate Kilo JSONL locally. Never echo prompts, paths or tool inputs."""
import argparse
import json
from pathlib import Path


def measure(path, expected):
    times, seen, replies = [], set(), []
    calls = repeats = failures = steps = 0
    tokens = dict.fromkeys(("input", "output", "reasoning", "cache_read", "cache_write"), 0)
    done = False
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        p = e.get("part", {})
        if isinstance(e.get("timestamp"), (float, int)):
            times.append(e["timestamp"])
        if e.get("type") == "error":
            failures += 1
        if e.get("type") == "text":
            replies.append(p.get("text", ""))
        if e.get("type") == "step_finish":
            steps += 1
            done = p.get("reason") == "stop"
            t = p.get("tokens") or {}
            for k in ("input", "output", "reasoning"):
                tokens[k] += t.get(k, 0) or 0
            for k in ("read", "write"):
                tokens["cache_" + k] += (t.get("cache") or {}).get(k, 0) or 0
        if e.get("type") == "tool_use":
            state = p.get("state", {})
            if state.get("status") not in ("completed", "error"):
                continue
            calls += 1
            failures += state["status"] == "error"
            key = (p.get("tool"), json.dumps(state.get("input"), sort_keys=True))
            repeats += key in seen
            seen.add(key)
    return dict(event_ms=max(times)-min(times) if len(times)>1 else None,
                tokens=tokens if steps else None, calls=calls, repeated_inputs=repeats,
                failures=failures, stopped=done, exact_pass=bool(done and replies and
                replies[-1].strip() == expected and not failures) if expected else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("streams", nargs="+", type=Path)
    parser.add_argument("--expected", help="Exact expected final reply")
    args = parser.parse_args()
    print(json.dumps([measure(p, args.expected) for p in args.streams], indent=2))
