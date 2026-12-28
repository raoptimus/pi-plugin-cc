#!/usr/bin/env python3
"""Register or verify plugins/pi in Antigravity (~/.gemini/config/plugins.json).

Block-level merge: preserves foreign entries/inherits untouched, refuses symlinks
or foreign copies of the same plugin without writing anything. `update` is strictly
read-only and always exits 0.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path


def has_symlink_in_chain(home: Path, target: Path) -> bool:
    for parent in [target, *target.parents]:
        if parent == home or home in parent.parents:
            if parent.is_symlink():
                return True
        if parent == home:
            break
    return False


def cmd_install(home: Path, plugins_root: Path, plugin: str) -> int:
    home = home.resolve()
    plugins_root = plugins_root.resolve()
    if shutil.which("agy") is None:
        print("agy-install: WARN — agy not found in PATH; writing config anyway")

    target = home / ".gemini" / "config" / "plugins.json"
    if has_symlink_in_chain(home, target):
        print(f"agy-install: CONFLICT — symlink in path {target}", file=sys.stderr)
        return 1

    desired = {"path": str(plugins_root), "include_only": [plugin]}
    if target.exists():
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"agy-install: CONFLICT — invalid JSON in {target}: {exc}", file=sys.stderr)
            return 1
    else:
        data = {"entries": []}

    if not isinstance(data, dict) or not isinstance(data.get("entries", []), list):
        print(f"agy-install: CONFLICT — {target} must be a JSON object with an entries array", file=sys.stderr)
        return 1

    entries = list(data.get("entries", []))
    foreign = [
        e.get("path")
        for e in entries
        if isinstance(e, dict)
        and isinstance(e.get("path"), str)
        and str(Path(os.path.expanduser(e["path"])).resolve()) != str(plugins_root)
        and isinstance(e.get("include_only"), list)
        and plugin in e["include_only"]
    ]
    if foreign:
        print(f"agy-install: CONFLICT — foreign {plugin} entry: {', '.join(foreign)}", file=sys.stderr)
        return 1

    idx = next(
        (
            i
            for i, e in enumerate(entries)
            if isinstance(e, dict)
            and isinstance(e.get("path"), str)
            and str(Path(os.path.expanduser(e["path"])).resolve()) == str(plugins_root)
        ),
        -1,
    )
    if idx >= 0 and entries[idx] == desired:
        print(f"  KEEP   {target}")
        return 0

    status = "UPDATE" if idx >= 0 else "CREATE"
    if idx >= 0:
        entries[idx] = desired
    else:
        entries.append(desired)

    updated = dict(data)
    updated["entries"] = entries
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".plugins.json.")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write((json.dumps(updated, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, target)
    finally:
        tmp_path.unlink(missing_ok=True)

    print(f"  {status:<6} {target}")
    print("agy-install: done. Restart agy session to apply.")
    return 0


def cmd_update(home: Path, plugins_root: Path, plugin: str) -> int:
    home = home.resolve()
    plugins_root = plugins_root.resolve()
    cfg = home / ".gemini" / "config"
    target = cfg / "plugins.json"

    if not cfg.is_dir() and shutil.which("agy") is None:
        print(f"agy-sync: no agy config ({cfg}) — skipping")
        return 0
    if not target.is_file():
        print(f"agy-sync: WARN — {target} missing; run make install-agy")
        return 0
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"agy-sync: WARN — invalid JSON in {target}: {exc}")
        return 0
    entries = data.get("entries", []) if isinstance(data, dict) else []
    if not isinstance(entries, list):
        print(f"agy-sync: WARN — {target} entries is not an array")
        return 0

    foreign = [
        e.get("path")
        for e in entries
        if isinstance(e, dict)
        and isinstance(e.get("path"), str)
        and str(Path(os.path.expanduser(e["path"])).resolve()) != str(plugins_root)
        and isinstance(e.get("include_only"), list)
        and plugin in e["include_only"]
    ]
    if foreign:
        print(f"agy-sync: WARN — foreign {plugin} entry: {', '.join(foreign)}")

    matched = [
        e
        for e in entries
        if isinstance(e, dict)
        and isinstance(e.get("path"), str)
        and str(Path(os.path.expanduser(e["path"])).resolve()) == str(plugins_root)
        and (not isinstance(e.get("include_only"), list) or plugin in e["include_only"])
    ]
    if matched:
        print(f"agy-sync: {plugin} -> {plugins_root} (this checkout)")
    else:
        print(f"agy-sync: WARN — {plugins_root} not registered in {target}; run make install-agy")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "update"])
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--plugins-root", type=Path, required=True)
    parser.add_argument("--plugin", default="pi")
    args = parser.parse_args(argv)
    if args.action == "install":
        return cmd_install(args.home, args.plugins_root, args.plugin)
    return cmd_update(args.home, args.plugins_root, args.plugin)


if __name__ == "__main__":
    sys.exit(main())
