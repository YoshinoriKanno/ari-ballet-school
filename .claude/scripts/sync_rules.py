#!/usr/bin/env python3
"""Sync rules between .cursor/rules/*.mdc and .claude/rules/*.md.

The body is shared as is. Only the frontmatter is converted:

  Cursor                       Claude Code
  alwaysApply: true       <->  (no paths)
  globs: a, b             <->  paths: ["a", "b"]

When both sides exist and differ, the newer file wins.
A rule that exists on one side only is copied to the other.
Deleting a rule: delete it on both sides.

Run by the Claude Code hooks (.claude/settings.json) and the Cursor hooks
(.cursor/hooks.json). It can also be run by hand:
  python3 .claude/scripts/sync_rules.py
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CURSOR_DIR = os.path.join(ROOT, ".cursor", "rules")
CLAUDE_DIR = os.path.join(ROOT, ".claude", "rules")


def split_frontmatter(text):
    """Return (frontmatter lines, body). Without frontmatter: ([], text)."""
    if not text.startswith("---\n"):
        return [], text
    end = text.find("\n---\n", 4)
    if end == -1:
        return [], text
    return text[4:end].split("\n"), text[end + 5:]


def unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse(text):
    """Return (description, globs list, body) from either format."""
    lines, body = split_frontmatter(text)
    description = ""
    globs = []
    always = None
    key = None
    for line in lines:
        stripped = line.strip()
        if key == "paths" and stripped.startswith("- "):
            globs.append(unquote(stripped[2:]))
            continue
        key = None
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip()
        if k == "description":
            description = unquote(v)
        elif k == "globs":
            globs = [unquote(g) for g in v.split(",") if g.strip()]
        elif k == "alwaysApply":
            always = v.lower() == "true"
        elif k == "paths":
            key = "paths"
            if v.startswith("["):
                globs = [unquote(g) for g in v.strip("[]").split(",") if g.strip()]
    if always:
        globs = []
    return description, globs, body


def to_cursor(description, globs, body):
    lines = ["---", "description: " + description]
    if globs:
        lines.append("globs: " + ",".join(globs))
        lines.append("alwaysApply: false")
    else:
        lines.append("alwaysApply: true")
    lines.append("---")
    return "\n".join(lines) + "\n" + body


def to_claude(description, globs, body):
    lines = ["---", "description: " + description]
    if globs:
        lines.append("paths:")
        lines.extend('  - "%s"' % g for g in globs)
    lines.append("---")
    return "\n".join(lines) + "\n" + body


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text, source):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    # Give both files the same mtime so the copy is not seen as newer.
    st = os.stat(source)
    os.utime(path, (st.st_atime, st.st_mtime))
    print("sync-rules: %s -> %s" % (os.path.relpath(source, ROOT), os.path.relpath(path, ROOT)))


def names(directory, ext):
    if not os.path.isdir(directory):
        return set()
    return {f[: -len(ext)] for f in os.listdir(directory) if f.endswith(ext)}


def main():
    for name in sorted(names(CURSOR_DIR, ".mdc") | names(CLAUDE_DIR, ".md")):
        cursor_path = os.path.join(CURSOR_DIR, name + ".mdc")
        claude_path = os.path.join(CLAUDE_DIR, name + ".md")
        has_cursor = os.path.exists(cursor_path)
        has_claude = os.path.exists(claude_path)

        if has_cursor and has_claude:
            if parse(read(cursor_path)) == parse(read(claude_path)):
                continue
            cursor_newer = os.path.getmtime(cursor_path) >= os.path.getmtime(claude_path)
        else:
            cursor_newer = has_cursor

        if cursor_newer:
            write(claude_path, to_claude(*parse(read(cursor_path))), cursor_path)
        else:
            write(cursor_path, to_cursor(*parse(read(claude_path))), claude_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
