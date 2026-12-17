#!/usr/bin/env python3
"""
Import Obsidian notes into AFFiNE, preserving inter-note links.

Reads note files locally and pushes them through affine-mcp, so note bodies and
image bytes never pass through an agent's context. Two passes, because a link
target needs a docId before any body that references it can be written:

  pass 1  create every doc, build title -> docId
  pass 2  convert each body and push it, rewriting [[wikilinks]] to
          [label](LinkedPage:<docId>) so they become native AFFiNE references

Conversions applied to each body:
  frontmatter      dropped
  [[X]] / [[X|Y]]  native doc reference when X is in the import set, else plain
  > [!type] Title  plain quote block keeping Title in bold
  ```dataviewjs    dropped, replaced in place by a one-line note
  ```cardlink      bookmark block
  ![[image]]       image block (blob uploaded first)
  ![](http...)     downloaded, uploaded, image block

  python3 obsidian_import.py --vault PATH --start "Note Name" --depth 3 \
      --folder "Folder Name" [--dry-run]
  python3 obsidian_import.py --vault PATH --note "A" --note "B"

Exit codes: 0 ok, 1 problems, 2 bad usage.
"""
from __future__ import annotations

import argparse
import base64
import collections
import mimetypes
import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from affine_mcp import AffineMCP, resolve_workspace  # noqa: E402

WIKILINK = re.compile(r'\[\[([^\]|#]+?)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]')
EMBED = re.compile(r'^\s*!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]\s*$')
# Obsidian also writes plain markdown images; src is either a remote URL or a
# vault-relative (usually percent-encoded) filename.
MD_IMG = re.compile(r'^\s*!\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)\s*$')
FRONTMATTER = re.compile(r'\A---\n.*?\n---\n', re.S)
CALLOUT_HEAD = re.compile(r'^>\s*\[!(\w+)\][+-]?\s*(.*)$')
ZWSP = dict.fromkeys(map(ord, "​‌‍﻿"))

DV_NOTE = "*（原笔记此处为 Obsidian DataviewJS 动态查询，AFFiNE 不支持该语法，已删除）*"
EXTRA_MIME = {".webp": "image/webp", ".svg": "image/svg+xml", ".avif": "image/avif",
              ".heic": "image/heic", ".gif": "image/gif"}


def guess_mime(name: str) -> str:
    ext = Path(name).suffix.lower()
    return EXTRA_MIME.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def index_vault(vault: Path):
    notes, assets = {}, {}
    skip = {".git", ".obsidian", ".trash"}
    for p in vault.rglob("*"):
        if skip & set(p.parts) or not p.is_file():
            continue
        if p.suffix.lower() == ".md":
            notes.setdefault(p.stem, p)
        else:
            assets.setdefault(p.name, p)
    return notes, assets


def collect(notes, start, depth, seeds):
    """BFS over wikilinks from the seed notes."""
    order, seen = [], {}
    queue = [(s, 0) for s in (seeds or [start]) if s]
    for s, d in queue:
        seen[s] = d
        order.append(s)
    while queue:
        name, d = queue.pop(0)
        if d >= depth or name not in notes:
            continue
        body = notes[name].read_text(encoding="utf-8", errors="replace")
        for m in WIKILINK.finditer(body):
            t = m.group(1).strip()
            if t not in seen:
                seen[t] = d + 1
                order.append(t)
                queue.append((t, d + 1))
    return [n for n in order if n in notes], [n for n in order if n not in notes]


def convert_body(text: str, docmap: dict, assets: dict, remote_keys: dict):
    """Return an ordered op list: ('md', str) / ('image', name) / ('bookmark', url)."""
    text = FRONTMATTER.sub("", text, count=1).translate(ZWSP)
    lines = text.split("\n")
    ops, buf = [], []

    def flush():
        chunk = "\n".join(buf).strip("\n")
        if chunk.strip():
            ops.append(("md", chunk))
        buf.clear()

    i = 0
    while i < len(lines):
        ln = lines[i]

        if ln.strip().startswith("```"):
            fence = ln.strip()[3:].strip().lower()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            block = lines[i:j + 1]
            if fence == "dataviewjs":
                buf.append(DV_NOTE)
            elif fence == "cardlink":
                url = ""
                for b in block:
                    if b.strip().startswith("url:"):
                        url = b.split(":", 1)[1].strip().strip('"\'')
                        break
                if url:
                    flush()
                    ops.append(("bookmark", url))
                else:
                    buf.extend(block)
            else:
                buf.extend(block)
            i = j + 1
            continue

        m = EMBED.match(ln)
        if m:
            name = urllib.parse.unquote(m.group(1).strip())
            if name.lower().endswith(".md"):
                buf.append(f"*（原笔记此处内嵌了另一篇笔记：{name}）*")
            elif name in assets:
                flush()
                ops.append(("image", name))
            else:
                buf.append(f"*（原笔记此处的图片在库中不存在：{name}）*")
            i += 1
            continue

        m = MD_IMG.match(ln)
        if m:
            src = m.group(1)
            if src.startswith(("http://", "https://")):
                if src in remote_keys:
                    flush()
                    ops.append(("image", remote_keys[src]))
                else:
                    buf.append(ln)
            else:
                name = urllib.parse.unquote(src).split("/")[-1]
                if name in assets:
                    flush()
                    ops.append(("image", name))
                else:
                    buf.append(f"*（原笔记此处的图片在库中不存在：{name}）*")
            i += 1
            continue

        cm = CALLOUT_HEAD.match(ln)
        if cm:
            title = cm.group(2).strip()
            buf.append(f"> **{title}**" if title else ">")
            i += 1
            continue

        buf.append(ln)
        i += 1

    flush()

    # wikilinks -> native references, applied only to markdown chunks
    def sub_links(md: str) -> str:
        def rep(m):
            target, label = m.group(1).strip(), (m.group(2) or "").strip()
            did = docmap.get(target)
            shown = label or target
            return f"[{shown}](LinkedPage:{did})" if did else shown
        return WIKILINK.sub(rep, md)

    return [(k, sub_links(v)) if k == "md" else (k, v) for k, v in ops]


def upload_file(mcp, ws, path: Path, name: str | None = None):
    name = name or path.name
    raw = path.read_bytes()
    payload, err = mcp.call("upload_blob", {
        "workspaceId": ws, "content": base64.b64encode(raw).decode("ascii"),
        "encoding": "base64", "filename": name, "contentType": guess_mime(name),
    })
    if payload and payload.get("key"):
        if payload.get("size") != len(raw):
            return None, f"size mismatch: local {len(raw)}, server {payload.get('size')}"
        return payload["key"], None
    return None, err or "upload failed"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", required=True)
    ap.add_argument("--start", help="seed note title")
    ap.add_argument("--note", action="append", default=[], help="explicit note (repeatable)")
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--folder", help="sidebar folder to create and file the docs under")
    ap.add_argument("--parent-folder", help="existing folder id to nest --folder under")
    ap.add_argument("--workspace")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not args.start and not args.note:
        ap.error("need --start or --note")

    vault = Path(args.vault).expanduser().resolve()
    notes, assets = index_vault(vault)
    names, dangling = collect(notes, args.start, args.depth, args.note)
    if not names:
        print("no notes resolved"); return 2

    print(f"vault: {vault}")
    print(f"notes to import: {len(names)}")
    if dangling:
        real = [d for d in dangling if not re.search(r'\.(png|jpe?g|gif|webp|svg|pdf)$', d, re.I)]
        if real:
            print(f"unresolved wikilink targets ({len(real)}): {', '.join(real[:8])}")

    # collect assets referenced by the selected notes
    local_imgs, remote_urls = [], []
    for n in names:
        body = FRONTMATTER.sub("", notes[n].read_text(encoding="utf-8", errors="replace"), count=1)
        for ln in body.split("\n"):
            m = EMBED.match(ln)
            if m:
                nm = urllib.parse.unquote(m.group(1).strip())
                if not nm.lower().endswith(".md") and nm in assets and nm not in local_imgs:
                    local_imgs.append(nm)
            m = MD_IMG.match(ln)
            if m:
                src = m.group(1)
                if src.startswith(("http://", "https://")):
                    if src not in remote_urls:
                        remote_urls.append(src)
                else:
                    nm = urllib.parse.unquote(src).split("/")[-1]
                    if nm in assets and nm not in local_imgs:
                        local_imgs.append(nm)
    print(f"local images: {len(local_imgs)}   remote images: {len(remote_urls)}")

    if args.dry_run:
        for n in names:
            print(f"  {n}")
        return 0

    ws = resolve_workspace(args.workspace)
    problems = []
    with AffineMCP() as mcp:
        # --- blobs -------------------------------------------------------
        print("\n[1/5] uploading local images")
        for nm in local_imgs:
            key, err = upload_file(mcp, ws, assets[nm])
            print(f"   {'ok  ' if key else 'FAIL'} {nm}" + (f"  ({err})" if err else ""))
            if err: problems.append(f"image {nm}: {err}")

        remote_keys = {}
        if remote_urls:
            print("[1b/5] downloading + uploading remote images")
            with tempfile.TemporaryDirectory() as td:
                for url in remote_urls:
                    fname = urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name) or "remote.png"
                    dest = Path(td) / fname
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                        with urllib.request.urlopen(req, timeout=60) as r:
                            data = r.read()
                        dest.write_bytes(data)
                        if len(data) < 100 or data[:1] in (b"<",):
                            raise ValueError(f"not an image ({len(data)}B)")
                    except Exception as ex:
                        print(f"   FAIL {url[:60]} -> {ex}")
                        problems.append(f"remote image {url}: {ex}")
                        continue
                    key, err = upload_file(mcp, ws, dest, fname)
                    if key:
                        remote_keys[url] = key
                        print(f"   ok   {fname}  ({len(data)}B)")
                    else:
                        problems.append(f"remote image {url}: {err}")
                        print(f"   FAIL {fname}  ({err})")

        # --- pass 1: create docs ----------------------------------------
        print(f"\n[2/5] creating {len(names)} docs")
        docmap = {}
        for n in names:
            p, e = mcp.call("create_doc", {"workspaceId": ws, "title": n})
            if p and p.get("docId"):
                docmap[n] = p["docId"]
            else:
                problems.append(f"create_doc {n}: {e}")
                print(f"   FAIL {n}: {e}")
        print(f"   created {len(docmap)}")

        # --- pass 2: bodies ---------------------------------------------
        print("\n[3/5] writing bodies")
        sizes = {nm: assets[nm].stat().st_size for nm in local_imgs}
        for n in names:
            did = docmap.get(n)
            if not did: continue
            ops = convert_body(notes[n].read_text(encoding="utf-8", errors="replace"),
                               docmap, assets, remote_keys)
            nmd = nimg = nbm = 0
            for kind, val in ops:
                if kind == "md":
                    p, e = mcp.call("append_markdown", {"workspaceId": ws, "docId": did,
                                                        "markdown": val, "strict": False})
                    if not p:
                        problems.append(f"{n}: append_markdown: {e}")
                    else:
                        nmd += 1
                        for w in (p.get("warnings") or []):
                            problems.append(f"{n}: {w}")
                elif kind == "image":
                    body = {"workspaceId": ws, "docId": did, "type": "image", "sourceId": val}
                    if val in sizes: body["size"] = sizes[val]
                    p, e = mcp.call("append_block", body)
                    if not p: problems.append(f"{n}: image {val}: {e}")
                    else: nimg += 1
                elif kind == "bookmark":
                    p, e = mcp.call("append_block", {"workspaceId": ws, "docId": did,
                                                     "type": "bookmark", "url": val,
                                                     "bookmarkStyle": "horizontal"})
                    if not p: problems.append(f"{n}: bookmark {val}: {e}")
                    else: nbm += 1
            print(f"   {n[:42]:44} md={nmd} img={nimg} bm={nbm}")

        # --- organize ----------------------------------------------------
        folder_id = None
        if args.folder:
            print(f"\n[4/5] sidebar folder {args.folder!r}")
            body = {"workspaceId": ws, "name": args.folder}
            if args.parent_folder: body["parentId"] = args.parent_folder
            p, e = mcp.call("create_folder", body)
            if p and p.get("id"):
                folder_id = p["id"]
                print(f"   folder {folder_id}")
                for n in names:                      # serial: append-after-last
                    if n not in docmap: continue
                    p2, e2 = mcp.call("add_organize_link", {
                        "workspaceId": ws, "folderId": folder_id,
                        "type": "doc", "targetId": docmap[n]})
                    if not p2: problems.append(f"organize {n}: {e2}")
                print(f"   filed {len(docmap)} docs")
            else:
                problems.append(f"create_folder: {e}")

        print("\n[5/5] doc ids")
        for n in names:
            print(f"   {docmap.get(n, '-'):12} {n}")

    if problems:
        print(f"\nPROBLEMS ({len(problems)})")
        for p in problems[:40]: print(f"  - {p}")
        return 1
    print("\nimport clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
