"""Launch installed Chrome/Edge normally (no automation flags) with remote debugging.

The browser is meant for the USER to complete Cloudflare verification and log in
manually. Keep the window open: MoodleSession is a session cookie that is lost if
the browser exits. The FastAPI app can attach with:

    set BROWSER_CDP_URL=http://127.0.0.1:9222

and disconnect later without closing the browser or its logged-in session.
"""
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_DIR = PROJECT_ROOT / "data" / "browser-profile"
PORT = int(os.getenv("BROWSER_DEBUG_PORT", "9222"))
URL = os.getenv("ELEARNING_URL", "https://elearning.utdi.ac.id/")


def is_debug_ready(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as resp:
            return resp.status == 200
    except Exception:
        return False


def find_browser() -> Path:
    candidates = []
    env_path = os.getenv("BROWSER_EXECUTABLE")
    if env_path:
        candidates.append(Path(env_path))
    if os.name == "nt":
        for base in (os.getenv("PROGRAMFILES"), os.getenv("PROGRAMFILES(X86)"), os.getenv("LOCALAPPDATA")):
            if not base:
                continue
            candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
            candidates.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    for name in ("google-chrome", "chromium", "chrome", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise SystemExit("Chrome/Edge executable not found. Set BROWSER_EXECUTABLE.")


def main() -> None:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    if is_debug_ready(PORT):
        print(f"Remote debugging already ready at http://127.0.0.1:{PORT}")
        return
    browser = find_browser()
    args = [
        str(browser),
        f"--user-data-dir={PROFILE_DIR}",
        f"--remote-debugging-port={PORT}",
        "--remote-debugging-address=127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        URL,
    ]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Launched {browser.name} (pid={proc.pid}) with profile {PROFILE_DIR}")
    for _ in range(30):
        if is_debug_ready(PORT):
            print(f"Remote debugging ready at http://127.0.0.1:{PORT}")
            print("Complete Cloudflare/login manually, then KEEP THE BROWSER OPEN.")
            return
        time.sleep(0.5)
    print("Warning: remote debugging endpoint not ready yet; check the browser window.")


if __name__ == "__main__":
    main()
