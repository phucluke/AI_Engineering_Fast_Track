"""Compile application code and fail if a likely secret appears in tracked files."""
from pathlib import Path
import compileall, re, subprocess, sys

ROOT = Path(__file__).resolve().parents[1]
SECRET = re.compile(r"(sk-or-v1-[A-Za-z0-9]{8,}|sk-proj-[A-Za-z0-9]{8,}|sk-[A-Za-z0-9]{20,})")

def main() -> int:
    ok = True
    for folder in ("app", "scripts", "tests"):
        if not compileall.compile_dir(ROOT / folder, quiet=1):
            ok = False
    files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, text=True).splitlines()
    for rel in files:
        if rel.endswith((".png", ".jpg", ".pyc", ".pdf")):
            continue
        path = ROOT / rel
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        if SECRET.search(text) and "replace_at_runtime" not in text:
            print(f"possible secret in {rel}")
            ok = False
    print("LINT", "PASS" if ok else "FAIL")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
