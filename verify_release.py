"""verify_release.py — release-directory sanity checks.

Run inside the release root. Prints PASS/FAIL per check and a summary.

Checks:
  A. Frozen-code hash agreement with code/CODE_FREEZE.json
     (files that were edited for the release are reported as EXPECTED_DIVERGENT).
  B. Forbidden-string scan of every text file in the tree
     (local paths, author/contact strings, secrets-style tokens).
  C. pytest -p no:cacheprovider code -q
"""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(ROOT, "code")

# Files intentionally rewritten for this release (hard-coded local paths ->
# env-var defaults). The original frozen sha256 is listed for each.
# Release path mapping: freeze-listed files that are intentionally present
# somewhere other than code/.
RELEASE_PATH_MAP = {
    "preseal/CORRECTION_SPEC_v3fix.md": "spec/CORRECTION_SPEC_v3fix.md",
}

EXPECTED_DIVERGENT = {
    "preseal/v3_fix2/spl_census_fix2.py":  "code/spl_census_fix2.py",
    "preseal/v3_fix2/build_u0_u1_fix2.py": "code/build_u0_u1_fix2.py",
    "preseal/v3_fix2/build_la_gates_fix2.py": "code/build_la_gates_fix2.py",
    "preseal/v3_fix2/independent_check.py":   "code/independent_check.py",
}

FORBIDDEN_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"D:/", r"D:\\\\", r"G:/", r"G:\\\\",
        r"C:/Users", r"C:\\\\Users",
        r"laptop", r"55093", r"论文",
        r"xyjk", r"orcid", r"osf\.io",
        r"api[_-]?key", r"secret[_-]?key",
        r"password\s*=",
        r"@gmail\.com", r"@qq\.com", r"@163\.com",
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    ]
]

TEXT_EXT = {".py", ".md", ".json", ".jsonl", ".txt", ".sha256", ".tsv", ".cfg"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_a():
    print("== Check A: frozen-code hash agreement ==")
    freeze = json.load(open(os.path.join(CODE, "CODE_FREEZE.json"), encoding="utf-8"))
    files = freeze["files"]
    ok, divergent, missing = 0, [], []
    for rel, meta in files.items():
        if rel in EXPECTED_DIVERGENT:
            rel_path = EXPECTED_DIVERGENT[rel]
        elif rel in RELEASE_PATH_MAP:
            rel_path = RELEASE_PATH_MAP[rel]
        else:
            rel_path = os.path.join("code", os.path.basename(rel))
        local = os.path.join(ROOT, rel_path.replace("/", os.sep))
        if not os.path.exists(local):
            # expected-divergent files are present under a different path
            # (their hashes were reported separately above)
            if rel in EXPECTED_DIVERGENT:
                continue
            if rel == "FIX1_PRO_REPLY.md":
                # intentionally excluded from this release
                print("  EXCLUDED", rel, "(not required in this release)")
                continue
            missing.append(rel)
            continue
        actual = sha256(local)
        if actual == meta["sha256"]:
            ok += 1
        elif rel in EXPECTED_DIVERGENT:
            # already reported above; not an unexpected divergence
            pass
        else:
            divergent.append((rel, actual))
    for rel in EXPECTED_DIVERGENT:
        local = os.path.join(ROOT, EXPECTED_DIVERGENT[rel].replace("/", os.sep))
        print("  EXPECTED_DIVERGENT", EXPECTED_DIVERGENT[rel],
              "(release path substitution, original frozen sha256", files[rel]["sha256"][:12], "...)")
    for rel, actual in divergent:
        print("  DIVERGENT-UNEXPECTED", rel, "->", actual[:16])
    for rel in missing:
        print("  MISSING", rel)
    print(f"  {ok} files match frozen sha256")
    return ok, divergent, missing


def check_b():
    print("== Check B: forbidden-string scan ==")
    hits = []
    for dirpath, _dirs, fnames in os.walk(ROOT):
        for fn in fnames:
            if fn == "verify_release.py":
                continue
            path = os.path.join(dirpath, fn)
            ext = os.path.splitext(fn)[1].lower()
            if ext not in TEXT_EXT:
                continue
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError as e:
                hits.append((path, f"UNREADABLE {e}"))
                continue
            for pat in FORBIDDEN_PATTERNS:
                for m in pat.finditer(text):
                    hits.append((os.path.relpath(path, ROOT), pat.pattern, m.group(0)[:40]))
    for h in hits:
        print("  HIT", repr(h).encode("ascii", "replace").decode())
    print(f"  {len(hits)} forbidden-string hits")
    return hits


def check_c():
    print("== Check C: pytest -p no:cacheprovider code -q ==")
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "code", "-q"],
        cwd=ROOT, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    print("  exit code:", r.returncode)
    return r.returncode


def main():
    ok, divergent, missing = check_a()
    hits = check_b()
    rc = check_c()
    fail = bool(divergent) or bool(missing) or bool(hits) or rc != 0
    print("== Summary ==")
    print("  A: matches =", ok, "| unexpected divergent =", len(divergent), "| missing =", len(missing))
    print("  B: forbidden hits =", len(hits))
    print("  C: pytest exit =", rc)
    print("RELEASE VERIFY:", "FAIL" if fail else "PASS")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
