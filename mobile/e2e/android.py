"""SC-064-10: the installed app on an Android emulator in aeroplane mode. Start a home, add a thing, close the app, open it again.

Run by .github/workflows/android.yml. Only adb and Python's own library: python3 mobile/e2e/android.py app-release.apk pictures/"""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APP = "app.lastseen.phone"
APK, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)


def adb(*args: str, binary: bool = False, check: bool = True):
    r = subprocess.run(["adb", *args], capture_output=True, timeout=120)
    if check and r.returncode:
        raise SystemExit(f"adb {' '.join(args)}: {r.stderr.decode()}")
    return r.stdout if binary else r.stdout.decode(errors="replace")


def nodes() -> list[dict]:
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml", check=False)
    text = adb("shell", "cat", "/sdcard/ui.xml", check=False)
    try:
        return [n.attrib for n in ET.fromstring(text[text.index("<?xml"):]).iter("node")]
    except (ValueError, ET.ParseError):
        return []


def find(what: str, seconds: int = 40) -> dict:
    """A thing on the screen by its words, said or shown."""
    end = time.time() + seconds
    while time.time() < end:
        for n in nodes():
            if any(re.search(what, n.get(k) or "") for k in ("content-desc", "text", "hint")):
                return n
        time.sleep(1)
    shot("failed")
    seen = [n.get("content-desc") or n.get("text") for n in nodes()]
    raise SystemExit(f"Not on the screen: {what}\nThere is: {[s for s in seen if s]}")


def tap(what: str) -> None:
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", find(what)["bounds"]))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(1)


def scroll_to(what: str) -> None:
    """Down the list until it's there: only what is in view can be found."""
    for _ in range(8):
        if any(re.search(what, n.get(k) or "") for n in nodes() for k in ("content-desc", "text")):
            return
        w, h = map(int, re.findall(r"\d+", adb("shell", "wm", "size"))[-2:])
        adb("shell", "input", "swipe", str(w // 2), str(h * 7 // 10), str(w // 2), str(h * 4 // 10), "600")
        time.sleep(1)


def shot(name: str) -> None:
    (OUT / f"android-{name}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))


def start() -> float:
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
    return time.time()


adb("install", "-r", APK)
adb("shell", "cmd", "connectivity", "airplane-mode", "enable")
adb("shell", "svc", "wifi", "disable")
adb("shell", "svc", "data", "disable")
assert "enabled" in adb("shell", "cmd", "connectivity", "airplane-mode"), "still on a network"
adb("logcat", "-c")
start()
find("Start on this phone", 90)
shot("1-start")
tap("Start on this phone")
tap("^Start$")
find("Where did I last see")
tap("^Add a thing$")
find("What is it")
adb("shell", "input", "text", "Brown%sboots")
shot("2-add")
adb("shell", "input", "keyevent", "111")                     # Escape: the keyboard goes, the screen stays
scroll_to("^Shoe rack")
tap("^Shoe rack")
find("^Brown boots")
shot("3-find")
adb("shell", "am", "force-stop", APP)
began = start()
find("^Brown boots")
print(f"opened again with its things in {time.time() - began:.1f} s")
tap("^Catalog")
scroll_to("Shoe rack, 1 pair")
find("Shoe rack, 1 pair")
shot("4-catalog")
tap("^Places")
scroll_to("Shoe rack, 1 thing")
find("Shoe rack, 1 thing")
shot("5-places")
crashes = [line for line in adb("logcat", "-d", "-s", "AndroidRuntime:E", "ReactNativeJS:E").splitlines() if " E " in line]
assert not crashes, "\n".join(crashes)
print("works in aeroplane mode")
