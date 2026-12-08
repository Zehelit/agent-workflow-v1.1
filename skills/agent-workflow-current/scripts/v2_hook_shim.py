"""Stable synchronized Codex hook entry, independent of installed release versions."""

import json
from pathlib import Path
import sys


def main():
    path = Path(__file__).with_name("agwf_v2.py")
    router = {"__file__": str(path), "__name__": "_agwf_stable_router"}
    exec(compile(path.read_bytes(), path, "exec"), router)
    packet = {}
    try:
        data = sys.stdin.buffer.read(router["_MAX_INPUT"] + 1)
        router["require"](len(data) <= router["_MAX_INPUT"], "oversized AGWF hook event")
        packet = router["object_bytes"](data)
        result = router["hook"](router["codex_home"](), packet)
    except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError) as exc:
        print(f"AGWF hook: {exc}", file=sys.stderr)
        result = (router["_deny"]("AGWF sürümü veya hook doğrulaması başarısız.")
                  if packet.get("hook_event_name") == "PreToolUse"
                  else {"systemMessage": "AGWF sürümü veya hook doğrulaması başarısız."})
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
