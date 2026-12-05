"""T7 - independent R5 package integrity check.

Recomputes every hash and size from the files on disk, verifies bundle
completeness and the sidecar. Exits 1 on any mismatch.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
MANIFEST = BASE / "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt"
BUNDLE = BASE / "TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md"
SIDECAR = BASE / "BUNDLE_SHA256.txt"
SELF_RESULT = BASE / "T7_result.txt"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if b"\x00" in data[:4]:
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"cannot decode {path}")


def main() -> int:
    problems: list[str] = []
    if not MANIFEST.is_file():
        print("MISMATCH manifest missing")
        return 1
    lines = [line for line in read_text(MANIFEST).splitlines() if line.strip()]
    embedded: list[tuple[str, str]] = []
    external: list[str] = []
    for line in lines:
        parts = line.split("  ", 3)
        if parts[0] == "EXTERNAL":
            external.append(parts[3])
            continue
        digest, size, status, name = parts
        embedded.append((name, digest))
        path = BASE / name
        if not path.is_file():
            problems.append(f"MISMATCH missing {name}")
            continue
        actual = sha(path)
        actual_size = path.stat().st_size
        if actual != digest:
            problems.append(f"MISMATCH sha256 {name}: manifest={digest} disk={actual}")
        if str(actual_size) != size:
            problems.append(f"MISMATCH size {name}: manifest={size} disk={actual_size}")
        if status != "EMBEDDED":
            problems.append(f"MISMATCH status {name}: {status}")
    for name in external:
        if not (BASE / name).is_file():
            if name != SELF_RESULT.name:
                problems.append(f"MISMATCH external missing {name}")
    bundle_text = read_text(BUNDLE)
    for name, _ in embedded:
        if read_text(BASE / name) not in bundle_text:
            problems.append(f"MISMATCH not-in-bundle {name}")
    manifest_text = read_text(MANIFEST)
    if manifest_text not in bundle_text:
        problems.append("MISMATCH manifest not embedded verbatim")
    sidecar = read_text(SIDECAR)
    values = dict(
        line.split("=", 1) for line in sidecar.splitlines() if "=" in line
    )
    if values.get("sha256") != sha(BUNDLE):
        problems.append(
            f"MISMATCH bundle sha256 sidecar={values.get('sha256')} disk={sha(BUNDLE)}"
        )
    if values.get("bytes") != str(BUNDLE.stat().st_size):
        problems.append(
            f"MISMATCH bundle bytes sidecar={values.get('bytes')} disk={BUNDLE.stat().st_size}"
        )
    if values.get("bundle") != BUNDLE.name:
        problems.append("MISMATCH sidecar bundle name")
    for problem in problems:
        print(problem)
    print(
        f"embedded={len(embedded)} external={len(external)} "
        f"problems={len(problems)}"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())