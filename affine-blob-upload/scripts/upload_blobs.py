#!/usr/bin/env python3
"""
Upload local files into AFFiNE workspace storage and print their blob keys.

The base64 payload stays inside this process, so file size does not consume
agent context. Verified byte-exact on files up to ~700 KB.

  python3 upload_blobs.py FILE [FILE ...] [--workspace WS] [--json OUT.json]
  python3 upload_blobs.py --dir ./images --glob '*.png' [--workspace WS]

Exit codes: 0 all uploaded, 1 one or more failed, 2 bad usage.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from affine_mcp import AffineMCP, resolve_workspace  # noqa: E402


def collect(args) -> list[Path]:
    files: list[Path] = [Path(f).expanduser() for f in args.files]
    if args.dir:
        base = Path(args.dir).expanduser()
        for pat in (args.glob or ["*"]):
            files.extend(sorted(p for p in base.glob(pat) if p.is_file()))
    # de-duplicate, preserve order
    seen, out = set(), []
    for f in files:
        r = f.resolve()
        if r not in seen:
            seen.add(r)
            out.append(f)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="files to upload")
    ap.add_argument("--dir", help="directory to take files from")
    ap.add_argument("--glob", action="append", help="glob within --dir (repeatable)")
    ap.add_argument("--workspace", help="AFFiNE workspace id")
    ap.add_argument("--json", dest="json_out", help="write name->key map to this file")
    args = ap.parse_args()

    files = collect(args)
    if not files:
        ap.error("no input files (pass paths, or --dir with --glob)")

    missing = [f for f in files if not f.is_file()]
    if missing:
        for f in missing:
            print(f"MISSING        {f}", file=sys.stderr)
        return 2

    ws = resolve_workspace(args.workspace)
    mapping: dict[str, str] = {}
    ok = fail = 0

    with AffineMCP() as mcp:
        info = mcp.server_info
        print(f"connected: {info.get('name')} {info.get('version')}   workspace={ws}\n")
        for f in files:
            payload, err = mcp.upload_file(ws, f)
            key = (payload or {}).get("key")
            if not key:
                detail = err or (payload or {}).get("error") or "unknown error"
                print(f"FAILED         {f.name}\n               {detail}")
                fail += 1
                continue
            local = payload.get("_localSize")
            server = payload.get("size")
            status = "OK" if local == server else "SIZE-MISMATCH"
            print(f"{status:14} {f.name}")
            print(f"               key={key}")
            print(f"               {payload.get('contentType')}  local={local}B  server={server}B")
            mapping[f.name] = key
            ok += 1
            if local != server:
                fail += 1

    print(f"\n{ok} uploaded, {fail} failed")
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"key map written to {args.json_out}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
