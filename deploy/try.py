"""Use what `docker compose up` started, from outside, the way a person would (spec 065). For CI: the name is home.localhost, which Caddy
gives a certificate of its own, so nothing here checks who signed it."""
import http.cookiejar
import json
import re
import ssl
import subprocess
import time
import urllib.error
import urllib.request

BASE = "https://home.localhost"
trust = ssl._create_unverified_context()


def compose(*args: str) -> str:
    return subprocess.run(["docker", "compose", "-f", "deploy/compose.yaml", *args], capture_output=True, text=True, check=True,
                          env={"LASTSEEN_NAME": "home.localhost", "PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": "/tmp"}).stdout


def browser():
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=trust), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def ask(method: str, path: str, body=None):
        r = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                   headers={"X-Lastseen": "1", "Content-Type": "application/json", "Origin": BASE})
        try:
            with opener.open(r, timeout=20) as answer:
                return answer.status, answer.read(), answer.headers
        except urllib.error.HTTPError as answer:
            return answer.code, answer.read(), answer.headers
    return ask


def main() -> None:
    link = re.search(r"https://\S+", compose("exec", "-T", "lastseen", "lastseen", "host", "invite"))[0]
    assert link.startswith(BASE + "/#/join/"), link
    me, stranger = browser(), browser()
    for _ in range(30):                                          # the proxy may still be making its certificate
        try:
            page = me("GET", "/")
            if page[0] < 500:
                break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise SystemExit("nothing answers at " + BASE)
    assert page[0] == 200 and b"lastseen-hosted" in page[1] and "content-security-policy" in page[2]
    assert stranger("GET", "/api/items")[0] == 401
    person = {"code": link.rsplit("/", 1)[1], "login": "sam", "name": "Sam", "password": "four green umbrellas"}
    assert me("POST", "/api/account/join", person)[0] == 201
    assert me("POST", "/api/items", {"name": "Umbrella"})[0] == 201
    compose("restart", "lastseen")                                # an update: people stay signed in, and their things stay
    compose("up", "-d", "--wait")
    assert [i["name"] for i in json.loads(me("GET", "/api/items")[1])] == ["Umbrella"]
    assert me("GET", "/api/account/export")[1][:2] == b"\x1f\x8b"
    assert stranger("POST", "/api/account/sign-in", {"login": "sam", "password": "guess guess"})[0] == 403
    assert "Sam (sam, owner)" in compose("exec", "-T", "lastseen", "lastseen", "host", "list")
    print("Joined, added, restarted, exported: it works.")


main()
