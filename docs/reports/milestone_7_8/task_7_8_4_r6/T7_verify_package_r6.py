"""T7 - hardened package integrity verifier (TASK 7.8.4-R6).

Independent of the values recorded in the manifest: every SHA-256 and size is
recomputed from the bytes on disk. Path entries are resolved and confined to
the package root. Exits 1 on any mismatch, 0 only on a full match.

Manifest format (two-space separated, ``#`` comments ignored):

    <sha256>  <bytes>  EMBEDDED  <relative-path>
    EXTERNAL  <bytes|->  NOT-EMBEDDED  <relative-path>

External entries are files that cannot be embedded without a recursive hash
(the sidecar and the previous T7 result). They are checked for existence and,
where a size is recorded, for size; the sidecar is additionally verified
against the real bundle bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

EXTERNAL = "EXTERNAL"
EMBEDDED = "EMBEDDED"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if b"\x00" in data[:4]:
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", data, 0, len(data), "unsupported encoding")


def resolve_entry(root: Path, name: str) -> tuple[Path | None, str]:
    if not name or name != name.strip():
        return None, "empty or padded path"
    raw = Path(name)
    if raw.is_absolute():
        return None, "absolute path"
    candidate = (root / raw).resolve(strict=False)
    try:
        candidate.relative_to(root)
    except ValueError:
        return None, "path escapes package root"
    return candidate, ""


def parse_manifest(text: str) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    entries: list[tuple[str, str, str, str]] = []
    errors: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("  ", 3)
        if len(parts) != 4:
            errors.append(f"MISMATCH manifest line {number}: malformed")
            continue
        if parts[0] == EXTERNAL:
            entries.append((EXTERNAL, "-", parts[1], parts[3]))
        else:
            entries.append((parts[2], parts[0], parts[1], parts[3]))
    return entries, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_root")
    parser.add_argument("--manifest", default="TASK_7_8_4_R6_MANIFEST.txt")
    parser.add_argument("--bundle", default="TASK_7_8_4_R6_COMPLETE_BUNDLE.md")
    parser.add_argument("--sidecar", default="BUNDLE_SHA256.txt")
    parser.add_argument("--result", default="T7_result.txt")
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument("--require-result", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.package_root).resolve(strict=False)
    problems: list[str] = []
    manifest_path = root / args.manifest
    bundle_path = root / args.bundle
    sidecar_path = root / args.sidecar
    result_path = root / args.result

    if not manifest_path.is_file():
        print(f"MISMATCH manifest missing: {args.manifest}")
        return 1
    entries, errors = parse_manifest(read_text(manifest_path))
    problems += errors

    seen: set[str] = set()
    embedded: list[str] = []
    external: list[str] = []
    for kind, digest, size, name in entries:
        if name in seen:
            problems.append(f"MISMATCH duplicate manifest entry: {name}")
        seen.add(name)
        path, reason = resolve_entry(root, name)
        if path is None:
            problems.append(f"MISMATCH path {name}: {reason}")
            continue
        if not path.is_file():
            if name == args.result and not args.require_result:
                external.append(name)
                continue
            problems.append(f"MISMATCH missing {kind.lower()} file: {name}")
            continue
        if kind == EMBEDDED:
            embedded.append(name)
            actual_size = path.stat().st_size
            if str(actual_size) != size:
                problems.append(
                    f"MISMATCH size {name}: manifest={size} disk={actual_size}"
                )
            actual_sha = sha256(path)
            if actual_sha != digest:
                problems.append(
                    f"MISMATCH sha256 {name}: manifest={digest} disk={actual_sha}"
                )
        else:
            external.append(name)
            if size != "-" and str(path.stat().st_size) != size:
                problems.append(
                    f"MISMATCH size {name}: manifest={size} disk={path.stat().st_size}"
                )

    for required in args.require:
        if required not in seen:
            problems.append(f"MISMATCH required entry missing from manifest: {required}")

    if not bundle_path.is_file():
        problems.append(f"MISMATCH bundle missing: {args.bundle}")
        bundle_text = ""
    else:
        bundle_text = read_text(bundle_path)
        for name in embedded:
            if read_text(root / name) not in bundle_text:
                problems.append(f"MISMATCH not embedded verbatim: {name}")
        if read_text(manifest_path) not in bundle_text:
            problems.append("MISMATCH manifest not embedded verbatim")

    if not sidecar_path.is_file():
        problems.append(f"MISMATCH sidecar missing: {args.sidecar}")
    elif bundle_path.is_file():
        values = dict(
            line.split("=", 1)
            for line in read_text(sidecar_path).splitlines()
            if "=" in line
        )
        if values.get("bundle") != bundle_path.name:
            problems.append(
                f"MISMATCH sidecar bundle name: {values.get('bundle')} disk={bundle_path.name}"
            )
        if values.get("sha256") != sha256(bundle_path):
            problems.append(
                f"MISMATCH bundle sha256: sidecar={values.get('sha256')} disk={sha256(bundle_path)}"
            )
        if values.get("bytes") != str(bundle_path.stat().st_size):
            problems.append(
                f"MISMATCH bundle bytes: sidecar={values.get('bytes')} disk={bundle_path.stat().st_size}"
            )

    if result_path.is_file():
        result_text = read_text(result_path)
        if "problems=0" not in result_text:
            problems.append("MISMATCH previous T7 result does not record a clean run")
        elif "exit=1" in result_text:
            problems.append("MISMATCH previous T7 result records a failed run")
    elif args.require_result:
        problems.append(f"MISMATCH previous T7 result missing: {args.result}")

    for problem in problems:
        print(problem)
    print(
        f"embedded={len(embedded)} external={len(external)} problems={len(problems)}"
    )
    print("exit=0" if not problems else "exit=1")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())