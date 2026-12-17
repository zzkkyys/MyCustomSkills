#!/usr/bin/env python3
"""
Post-import verification for AFFiNE docs.

Reports per doc: block count, image blocks, bookmark blocks, leftover
placeholder markers, and outgoing document links. Flags links pointing outside
the supplied doc set (dangling references from a partial import).

Bookmark blocks are reported because `append_markdown` silently degrades every
`![](url)` into a bookmark. A bookmark you did not deliberately create is very
likely a remote image that failed to become an image block. read_doc does not
expose the bookmark url, so this needs a human eyeball -- see
references/obsidian-to-affine.md for the download-and-reupload fix.

  python3 verify_docs.py --doc DOCID [--doc DOCID ...]
  python3 verify_docs.py --doc DOCID --image-dir path/to/attachments

Image linkage IS verified: read_doc returns only id/parentId/flavour for
affine:image blocks (no sourceId), but export_doc_markdown renders each one as
`![](affine://blob/<key>)`, so the key is recoverable there. The `linked` column
reports how many image blocks resolve to a blob key; anything less than `images`
means a block exists but points at nothing.

Pass --image-dir (repeatable) to additionally confirm every key corresponds to a
real local file — this catches a block wired to a key that was never uploaded.

Still not checked: that the blob actually decodes and renders. AFFiNE serves
blobs only to an authenticated session, so confirm rendering in a browser once.

Reading happens inside this process, so large documents do not consume agent
context; only the summary table comes back.

Exit codes: 0 clean, 1 problems found, 2 bad usage.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from affine_mcp import AffineMCP, resolve_workspace  # noqa: E402

import unicodedata


def dwidth(s: str) -> int:
    """Display width, counting East-Asian wide characters as two columns."""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def pad(s: str, width: int) -> str:
    return s + " " * max(0, width - dwidth(s))


def trunc(s: str, width: int) -> str:
    out = ""
    for c in s:
        if dwidth(out) + dwidth(c) > width:
            break
        out += c
    return out

DEFAULT_PATTERN = r"（图片未迁移：(.+?)）"


def refs_in_block(b: dict) -> set[str]:
    out: set[str] = set()

    def scan(deltas):
        for d in deltas or []:
            r = (d.get("attributes") or {}).get("reference")
            if r and r.get("pageId"):
                out.add(r["pageId"])

    scan(b.get("deltas"))
    for row in b.get("tableCellDeltas") or []:
        for col in row:
            scan(col)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--doc", action="append", required=True, help="doc id (repeatable)")
    ap.add_argument("--workspace", help="AFFiNE workspace id")
    ap.add_argument("--pattern", default=DEFAULT_PATTERN, help="placeholder regex")
    ap.add_argument("--image-dir", action="append", default=[],
                    help="directory holding the source images (repeatable); "
                         "when given, every blob key must match a real file")
    args = ap.parse_args()

    marker = re.compile(args.pattern)
    ws = resolve_workspace(args.workspace)
    docset = set(args.doc)
    rows, problems = [], []
    t_img = t_ph = t_ref = t_bm = t_src = 0
    img_dirs = [os.path.abspath(os.path.expanduser(d)) for d in args.image_dir]
    blob_re = re.compile(r'!\[[^\]]*\]\(affine://blob/([^)]+)\)')

    with AffineMCP() as mcp:
        for doc in args.doc:
            payload, err = mcp.call("read_doc", {"workspaceId": ws, "docId": doc})
            if not payload:
                problems.append(f"{doc}: read_doc failed: {err}")
                rows.append((doc, "-", "-", "-", "-", "-", "-", "READ FAILED"))
                continue
            title = trunc(payload.get("title") or doc, 30)
            blocks = payload.get("blocks", [])
            imgs = [b for b in blocks if b.get("flavour") == "affine:image"]
            bms = [b for b in blocks if b.get("flavour") == "affine:bookmark"]
            phs = [b for b in blocks if marker.search(b.get("text") or "")]
            refs: set[str] = set()
            for b in blocks:
                refs |= refs_in_block(b)

            keys: list[str] = []
            if imgs:
                exp, eerr = mcp.call("export_doc_markdown",
                                     {"workspaceId": ws, "docId": doc})
                if exp:
                    keys = [urllib.parse.unquote(k)
                            for k in blob_re.findall(exp.get("markdown") or "")]
                else:
                    problems.append(f"{doc}: export_doc_markdown failed: {eerr}")

            notes = []
            if imgs and len(keys) < len(imgs):
                notes.append(f"{len(imgs) - len(keys)} image block(s) with no blob key")
                problems.append(f"{title}: {len(imgs) - len(keys)} image block(s) "
                                f"carry no sourceId")
            if img_dirs and keys:
                missing = [k for k in keys
                           if not any(os.path.isfile(os.path.join(d, k)) for d in img_dirs)]
                if missing:
                    notes.append(f"{len(missing)} key(s) with no source file")
                    for k in missing:
                        problems.append(f"{title}: blob key has no local source file: {k}")

            dangling = sorted(refs - docset)
            if dangling:
                notes.append(f"dangling->{dangling}")
                problems.append(f"{title}: links to docs outside the set: {dangling}")
            if phs:
                notes.append(f"{len(phs)} marker(s) left")
                problems.append(f"{title}: {len(phs)} placeholder marker(s) still present")
            if bms:
                notes.append(f"{len(bms)} bookmark(s): confirm none is a degraded image")

            t_img += len(imgs); t_ph += len(phs); t_ref += len(refs)
            t_bm += len(bms); t_src += len(keys)
            rows.append((title, len(blocks), len(imgs), len(keys), len(bms),
                         len(phs), len(refs), "; ".join(notes) or "ok"))

    w = max((dwidth(str(r[0])) for r in rows), default=10)
    print(f"{pad('doc', w)}  {'blocks':>6}  {'images':>6}  {'linked':>6}  {'bkmrk':>5}  "
          f"{'markers':>7}  {'links':>5}  notes")
    for r in rows:
        print(f"{pad(str(r[0]), w)}  {str(r[1]):>6}  {str(r[2]):>6}  {str(r[3]):>6}  "
              f"{str(r[4]):>5}  {str(r[5]):>7}  {str(r[6]):>5}  {r[7]}")
    print(f"\nTOTAL images={t_img}  linked={t_src}  bookmarks={t_bm}  "
          f"markers_left={t_ph}  doc_links={t_ref}")
    if not img_dirs:
        print("note: blob keys are resolved, but not matched against source files; "
              "pass --image-dir to check that too.")
    print("note: blob decoding/rendering is not checked here — confirm once in a browser.")

    if problems:
        print("\nPROBLEMS")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\nclean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
