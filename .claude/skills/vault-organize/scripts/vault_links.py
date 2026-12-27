#!/usr/bin/env python3
"""Obsidian Vault のリンク調査と、移動に伴うリンク書き換えを行う。

使い方:
  python3 vault_links.py scan <dir>              # ディレクトリの棚卸し（JSON）
  python3 vault_links.py move <moves.json>       # 移動計画のドライラン
  python3 vault_links.py move <moves.json> --apply

moves.json は Vault ルートからの相対パスの対応表:
  {"旧/パス/ノート.md": "新/パス/ノート.md", ...}
ノートを動かすと、同名の `ノート名.assets/` も一緒に動く。
Vault 全体の wikilink（[[...]] / ![[...]]）と、移動したノート内の相対リンクを書き換える。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

EXCLUDE_DIRS = {".git", ".obsidian", ".trash", ".claude", ".cursor", "node_modules"}
WIKILINK = re.compile(r"(!?)\[\[([^\]\|#\^\n]*)([#\^][^\]\|\n]*)?(\|[^\]\n]*)?\]\]")
MDLINK = re.compile(r"(!?)\[([^\]\n]*)\]\((<[^>\n]+>|[^)\s]+)((?:\s+\"[^\"]*\")?)\)")
CODE_FENCE = re.compile(r"^(```|~~~)")


def vault_root() -> Path:
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(out.stdout.strip()) if out.returncode == 0 else Path.cwd()


ROOT = vault_root()


def all_files() -> list[str]:
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for f in filenames:
            if f == ".DS_Store":
                continue
            files.append(str((Path(dirpath) / f).relative_to(ROOT)))
    return sorted(files)


def link_key(rel: str) -> str:
    """wikilink で使う名前（.md は拡張子を省く）。"""
    return rel[:-3] if rel.endswith(".md") else rel


class Resolver:
    def __init__(self, files: list[str]):
        self.files = set(files)
        self.by_name: dict[str, list[str]] = {}
        for f in files:
            self.by_name.setdefault(Path(link_key(f)).name.lower(), []).append(f)

    def resolve(self, target: str, source: str) -> str | None:
        t = target.strip()
        if not t:
            return source  # [[#見出し]] は自分自身
        cands = [t, t + ".md"]
        if "/" in t:
            # パス指定: Vault ルート相対、またはソースからの相対、または末尾一致
            src_dir = str(Path(source).parent)
            for c in cands:
                if c in self.files:
                    return c
                rel = os.path.normpath(os.path.join(src_dir, c))
                if rel in self.files:
                    return rel
            name = Path(t).name.lower()
            hits = [f for f in self.by_name.get(name, []) + self.by_name.get(name.removesuffix(".md"), [])
                    if link_key(f).lower().endswith(t.lower().removesuffix(".md"))]
            return sorted(hits, key=len)[0] if hits else None
        hits = self.by_name.get(t.lower(), []) or self.by_name.get(t.lower().removesuffix(".md"), [])
        if not hits:
            return None
        # 同名が複数ある場合は、ソースに近いもの → 短いパスを優先
        src_dir = str(Path(source).parent)
        return sorted(hits, key=lambda h: (not h.startswith(src_dir), len(h)))[0]

    def is_unique(self, rel: str) -> bool:
        return len(self.by_name.get(Path(link_key(rel)).name.lower(), [])) == 1


def iter_links(text: str):
    """コードブロック外の wikilink / mdlink を (kind, match) で返す。"""
    in_fence = False
    offset = 0
    for line in text.splitlines(keepends=True):
        if CODE_FENCE.match(line.lstrip()):
            in_fence = not in_fence
        elif not in_fence:
            for m in WIKILINK.finditer(line):
                yield "wiki", m, offset
            for m in MDLINK.finditer(line):
                yield "md", m, offset
        offset += len(line)


def md_target(raw: str) -> str | None:
    t = raw[1:-1] if raw.startswith("<") else raw
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", t) or t.startswith("#"):
        return None  # URL・obsidian://・ページ内アンカー
    return unquote(t.split("#")[0])


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ---------------------------------------------------------------- scan

def first_heading(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def cmd_scan(target_dir: str) -> None:
    files = all_files()
    res = Resolver(files)
    tdir = str(Path(target_dir).resolve().relative_to(ROOT)) if Path(target_dir).is_absolute() else target_dir.rstrip("/")
    inside = [f for f in files if f.startswith(tdir + "/")]
    inside_set = set(inside)
    notes = []
    for f in inside:
        if not f.endswith(".md"):
            continue
        text = read(f)
        out_links, broken = [], []
        for kind, m, _ in iter_links(text):
            if kind == "wiki":
                r = res.resolve(m.group(2), f)
                (out_links if r else broken).append(r or m.group(0))
            else:
                t = md_target(m.group(3))
                if t is None:
                    continue
                r = os.path.normpath(os.path.join(str(Path(f).parent), t))
                (out_links if r in res.files else broken).append(r if r in res.files else m.group(0))
        notes.append({
            "path": f,
            "title": first_heading(text),
            "lines": text.count("\n") + 1,
            "bytes": len(text.encode()),
            "links_out": sorted(set(out_links)),
            "broken_links": broken,
        })
    # 被リンク（Vault 全体から）
    backlinks: dict[str, set[str]] = {}
    for f in files:
        if not f.endswith(".md"):
            continue
        try:
            text = read(f)
        except UnicodeDecodeError:
            continue
        for kind, m, _ in iter_links(text):
            if kind != "wiki":
                continue
            r = res.resolve(m.group(2), f)
            if r in inside_set and r != f:
                backlinks.setdefault(r, set()).add(f)
    for n in notes:
        n["backlinks"] = sorted(backlinks.get(n["path"], []))
        n["backlinks_from_outside"] = [b for b in n["backlinks"] if b not in inside_set]
    others = [f for f in inside if not f.endswith(".md") and ".assets/" not in f]
    print(json.dumps({
        "dir": tdir,
        "notes": notes,
        "non_note_files_outside_assets": others,
        "assets_dirs": sorted({f.split(".assets/")[0] + ".assets" for f in inside if ".assets/" in f}),
    }, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- move

def expand_moves(moves: dict[str, str], files: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    fset = set(files)
    for old, new in moves.items():
        old, new = old.rstrip("/"), new.rstrip("/")
        if old in fset:
            out[old] = new
            if old.endswith(".md"):  # 付属の .assets も動かす
                a_old, a_new = old[:-3] + ".assets", new[:-3] + ".assets"
                for f in files:
                    if f.startswith(a_old + "/") and f not in moves:
                        out[f] = a_new + f[len(a_old):]
        else:  # ディレクトリ
            hits = [f for f in files if f.startswith(old + "/")]
            if not hits:
                sys.exit(f"見つからない: {old}")
            for f in hits:
                out[f] = new + f[len(old):]
    for o, n in out.items():
        if n in fset and n not in out:
            sys.exit(f"移動先が既に存在する: {o} -> {n}")
    if len(set(out.values())) != len(out):
        sys.exit("移動先が重複している")
    return out


def new_wiki_target(orig: str, old_dst: str, new_dst: str, after: Resolver) -> str:
    suffix = Path(old_dst).suffix.lower()
    had_ext = bool(suffix) and orig.strip().lower().endswith(suffix)
    full = new_dst if had_ext else link_key(new_dst)
    if "/" not in orig and after.is_unique(new_dst):
        return Path(full).name
    return full


def rel_path(from_note: str, to_file: str) -> str:
    return os.path.relpath(to_file, str(Path(from_note).parent) or ".")


def cmd_move(moves_path: str, apply: bool) -> None:
    files = all_files()
    moves = expand_moves(json.loads(Path(moves_path).read_text(encoding="utf-8")), files)
    before = Resolver(files)
    after = Resolver([moves.get(f, f) for f in files])
    edits: dict[str, str] = {}  # 旧パス -> 新しい本文
    changes: list[str] = []

    for src in files:
        if not src.endswith(".md"):
            continue
        try:
            text = read(src)
        except UnicodeDecodeError:
            continue
        new_src = moves.get(src, src)
        pieces, last = [], 0
        for kind, m, off in iter_links(text):
            start, end = off + m.start(), off + m.end()
            repl = None
            if kind == "wiki":
                orig = m.group(2)
                dst = before.resolve(orig, src)
                if dst and dst in moves and orig.strip():
                    tgt = new_wiki_target(orig, dst, moves[dst], after)
                    if tgt != orig:
                        repl = f"{m.group(1)}[[{tgt}{m.group(3) or ''}{m.group(4) or ''}]]"
            else:
                raw = m.group(3)
                t = md_target(raw)
                if t is not None:
                    dst = os.path.normpath(os.path.join(str(Path(src).parent), t))
                    if dst in before.files and (dst in moves or src in moves):
                        p = rel_path(new_src, moves.get(dst, dst))
                        if raw.lstrip("<").startswith("./") and not p.startswith("."):
                            p = "./" + p
                        anchor = raw.strip("<>").split("#", 1)[1] if "#" in raw else None
                        if "%" in raw:
                            p = p.replace(" ", "%20")
                        if anchor:
                            p += "#" + anchor
                        if raw.startswith("<"):
                            p = f"<{p}>"
                        if p != raw:
                            repl = f"{m.group(1)}[{m.group(2)}]({p}{m.group(4)})"
            if repl:
                pieces.append(text[last:start] + repl)
                last = end
                changes.append(f"{src}: {m.group(0)} -> {repl}")
        if pieces:
            edits[src] = "".join(pieces) + text[last:]

    print("## 移動")
    for o, n in moves.items():
        print(f"  {o} -> {n}")
    print(f"\n## リンク書き換え（{len(changes)} 件 / {len(edits)} ファイル）")
    for c in changes:
        print("  " + c)
    if not apply:
        print("\n（ドライラン。実行は --apply）")
        return

    tracked = set(subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True).stdout.split("\0"))
    for o, n in moves.items():
        (ROOT / n).parent.mkdir(parents=True, exist_ok=True)
        if o in tracked:
            subprocess.run(["git", "mv", o, n], cwd=ROOT, check=True)
        else:
            (ROOT / o).rename(ROOT / n)
    for src, text in edits.items():
        (ROOT / moves.get(src, src)).write_text(text, encoding="utf-8")
    # 空になったディレクトリを掃除
    for o in sorted({str(Path(o).parent) for o in moves}, key=len, reverse=True):
        d = ROOT / o
        while d != ROOT and d.exists() and not any(p.name != ".DS_Store" for p in d.iterdir()):
            for p in d.iterdir():
                p.unlink()
            d.rmdir()
            d = d.parent
    print("\n適用した。")


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in {"scan", "move"}:
        sys.exit(__doc__)
    if sys.argv[1] == "scan":
        cmd_scan(sys.argv[2])
    else:
        cmd_move(sys.argv[2], "--apply" in sys.argv)


if __name__ == "__main__":
    main()
