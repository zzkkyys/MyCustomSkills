#!/usr/bin/env python3
"""
Replace placeholder paragraphs in AFFiNE docs with real image blocks.

Intended flow: when importing notes whose images cannot be embedded yet, leave a
marker paragraph such as

    （图片未迁移：my-figure.png）

at the exact position, then run this script after uploading the blobs. For each
marker it inserts an image block immediately after the paragraph and deletes the
paragraph, so the image lands exactly where the marker was.

  python3 attach_images.py --doc DOCID [--doc DOCID ...] --dir ./images
  python3 attach_images.py --doc DOCID --dir ./images --dry-run

The label inside the marker is matched against filenames in --dir by exact match
first, then unique prefix (so a shortened label still resolves). Ambiguous or
unmatched labels are reported and skipped, never guessed.

Exit codes: 0 all markers replaced, 1 some skipped/failed, 2 bad usage.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from affine_mcp import AffineMCP, resolve_workspace  # noqa: E402

DEFAULT_PATTERN = r"（图片未迁移：(.+?)）"


def resolve_label(label: str, names: list[str]) -> tuple[str | None, str]:
    label = label.strip()
    exact = [n for n in names if n == label]
    if len(exact) == 1:
        return exact[0], "exact"
    pref = [n for n in names if n.startswith(label)]
    if len(pref) == 1:
        return pref[0], "prefix"
    if not pref:
        return None, "no match"
    return None, f"ambiguous ({len(pref)} candidates)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--doc", action="append", required=True, help="doc id (repeatable)")
    ap.add_argument("--dir", required=True, help="directory holding the uploaded files")
    ap.add_argument("--workspace", help="AFFiNE workspace id")
    ap.add_argument("--pattern", default=DEFAULT_PATTERN,
                    help="regex with one capture group for the filename label")
    ap.add_argument("--caption", action="store_true",
                    help="use the marker label as the image caption")
    ap.add_argument("--dry-run", action="store_true", help="report matches, change nothing")
    args = ap.parse_args()

    img_dir = Path(args.dir).expanduser()
    if not img_dir.is_dir():
        ap.error(f"--dir is not a directory: {img_dir}")
    names = sorted(p.name for p in img_dir.iterdir() if p.is_file())
    if not names:
        ap.error(f"no files in {img_dir}")

    try:
        marker = re.compile(args.pattern)
    except re.error as e:
        ap.error(f"bad --pattern: {e}")
    if marker.groups < 1:
        ap.error("--pattern needs one capture group for the filename label")

    ws = resolve_workspace(args.workspace)
    total = done = skipped = 0

    with AffineMCP() as mcp:
        print(f"connected: {mcp.server_info.get('name')} {mcp.server_info.get('version')}"
              f"   workspace={ws}{'   [DRY RUN]' if args.dry_run else ''}")
        for doc in args.doc:
            payload, err = mcp.call("read_doc", {"workspaceId": ws, "docId": doc})
            if not payload:
                print(f"\n=== {doc}: read_doc failed: {err}")
                skipped += 1
                continue
            title = payload.get("title") or doc
            targets = []
            for b in payload.get("blocks", []):
                m = marker.search(b.get("text") or "")
                if m:
                    targets.append((b["id"], m.group(1)))
            print(f"\n=== {title} ({doc}) — {len(targets)} marker(s)")

            # Insert bottom-up so earlier block ids stay valid.
            for bid, label in targets:
                total += 1
                key, how = resolve_label(label, names)
                if not key:
                    print(f"  SKIP   '{label}': {how}")
                    skipped += 1
                    continue
                size = (img_dir / key).stat().st_size
                if args.dry_run:
                    print(f"  WOULD  {key}   ({how}, {size}B)  after block {bid}")
                    done += 1
                    continue
                block = {"workspaceId": ws, "docId": doc, "type": "image",
                         "sourceId": key, "size": size,
                         "placement": {"afterBlockId": bid}}
                if args.caption:
                    block["caption"] = label
                ins, e1 = mcp.call("append_block", block)
                if not (ins and ins.get("blockId")):
                    print(f"  FAIL   insert '{key}': {e1 or ins}")
                    skipped += 1
                    continue
                _, e2 = mcp.call("delete_block",
                                 {"workspaceId": ws, "docId": doc, "blockId": bid})
                if e2:
                    print(f"  PART   {key}  image={ins['blockId']}  MARKER LEFT: {e2}")
                    skipped += 1
                    continue
                print(f"  OK     {key}")
                print(f"         image={ins['blockId']}  marker removed")
                done += 1

    verb = "would replace" if args.dry_run else "replaced"
    print(f"\n{done}/{total} markers {verb}, {skipped} skipped/failed")
    return 0 if skipped == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
