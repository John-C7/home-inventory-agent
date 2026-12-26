"""Spec 037: the address QR labels start with (ADR-0024). The codes themselves are tested in web/src/lib/qr.test.ts."""
import pytest
from fastapi.testclient import TestClient

from lastseen.api import create_app
from lastseen.errors import DomainError
from lastseen.labels import clean_base

from .conftest import git

sc = pytest.mark.scenario
H = {"X-Lastseen": "1"}


@sc("SC-037-05")
def test_the_address_is_a_setting_of_this_computer(tmp_path):
    app = create_app(tmp_path / "data", allowed_hosts=["*.ts.net"])
    c = TestClient(app, base_url="http://127.0.0.1")
    w = app.state.world
    head = w.repo.head()
    assert c.get("/api/labels/base").json() == {"base": None, "reach": None}
    r = c.put("/api/labels/base", json={"base": " https://Mac.tail1.ts.net/ "}, headers=H)
    assert r.json() == {"base": "https://mac.tail1.ts.net", "reach": "ok"}
    assert c.get("/api/labels/base").json()["base"] == "https://mac.tail1.ts.net"
    assert c.put("/api/labels/base", json={"base": "http://192.168.1.20:8000"}, headers=H).json()["reach"] == "not_allowed"
    assert c.put("/api/labels/base", json={"base": "http://127.0.0.1:8000"}, headers=H).json()["reach"] == "loopback"
    assert c.put("/api/labels/base", json={"base": ""}, headers=H).json() == {"base": None, "reach": None}
    assert w.repo.head() == head and git(w, "status", "--porcelain") == ""
    assert c.put("/api/labels/base", json={"base": "https://mac.tail1.ts.net"}).status_code == 403       # no X-Lastseen


@sc("SC-037-06")
@pytest.mark.parametrize("bad", ["mac.ts.net", "ftp://mac", "javascript:alert(1)", "https://", "https://me:pw@mac.ts.net",
                                 "https://mac.ts.net/files", "https://mac.ts.net/?a=1", "https://mac.ts.net/#/x",
                                 "https://mac ts.net", "https://mac:99999", f"https://{'a' * 100}.net"])
def test_only_an_address(bad):
    with pytest.raises(DomainError):
        clean_base(bad)


@sc("SC-037-06")
def test_a_broken_file_is_no_address(tmp_path):
    app = create_app(tmp_path / "data")
    cfg = app.state.world.data_dir / "config"
    cfg.mkdir(exist_ok=True)
    (cfg / "labels.json").write_text('{"base": "javascript:alert(1)"}')
    assert TestClient(app, base_url="http://127.0.0.1").get("/api/labels/base").json() == {"base": None, "reach": None}
