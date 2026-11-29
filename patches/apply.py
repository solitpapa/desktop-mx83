"""Apply a reviewed patch to an exact pinned checkout; validate before any write."""
import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

def blob_sha(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected exactly one patch anchor: " + repr(old[:120]))
    return text.replace(old, new, 1)

def prepare(root):
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    actual = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if actual != manifest["revision"]:
        raise ValueError("Unexpected upstream revision")
    changes = {}
    for path, digest in manifest["hashes"].items():
        raw = (root / path).read_bytes()
        if blob_sha(raw) != digest:
            raise ValueError("Unexpected upstream blob: " + path)
        source = raw.decode("utf-8")
        for old, new in manifest["edits"][path]:
            source = once(source, old, new)
        source = manifest["full_replacements"].get(path, source)
        if path.endswith((".py", ".spec")):
            ast.parse(source, filename=path)
        changes[path] = source
    for name in ("track_artists.py", "private_config.py"):
        target = "qobuz_dl/" + name
        if (root / target).exists():
            raise ValueError("Refusing to overwrite " + target)
        source = (HERE / name).read_text(encoding="utf-8")
        ast.parse(source, filename=target)
        changes[target] = source
    target = "tests/test_custom_regression.py"
    if (root / target).exists():
        raise ValueError("Refusing to overwrite " + target)
    source = (HERE / "test_custom_regression.py").read_text(encoding="utf-8")
    ast.parse(source, filename=target)
    changes[target] = source
    return changes

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    changes = prepare(args.root)
    if not args.check:
        for path, source in changes.items():
            (args.root / path).write_text(source, encoding="utf-8")
    print(f"Validated {len(changes)} files; " + ("no writes" if args.check else "applied"))

if __name__ == "__main__":
    main()
