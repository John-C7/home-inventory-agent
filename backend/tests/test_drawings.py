"""Spec 066, the Claude part: drawings in code, out as words and back as shapes and nothing else. All of it is invented here."""
import re
import time
import xml.etree.ElementTree as ET

import pytest
from PIL import Image, ImageColor

from .conftest import app_client
from .test_closet import SHIRT, TROUSERS, blob, data, shape
from .test_studio import WEAR, add
from lastseen import closet, drawings
from lastseen.api import create_app
from lastseen.drawings import Unreadable, read
from lastseen.errors import DomainError

A, B = "a1b2c01", "a1b2c02"
BODY = '<path d="M100 100 H900 V900 H100 Z" fill="#1c1d28"/>'


def sheet(*squares: str, extra: str = "") -> str:
    return f'<svg xmlns="{drawings.SVG}" viewBox="0 0 {1000 * len(squares)} 1000">{extra}{"".join(squares)}</svg>'


def square(tag: str, n: int, body: str = BODY) -> str:
    return f'<svg id="ls{tag}" x="{1000 * n}" y="0" width="1000" height="1000" viewBox="0 0 1000 1000">{body}</svg>'


@pytest.mark.scenario("SC-066-11")
def test_claude_gets_words_of_its_own_with_measured_colours_and_ids(world):
    ids = add(world, WEAR[:2])
    pack = world.studio_pack({"items": ids, "app": "claude", "together": True})
    words = pack["instructions"]
    assert pack["app"] == "claude" and not pack["together"] and len(pack["files"]) == 2
    for iid, item in zip(ids, pack["items"]):
        assert item["tag"] == closet.garment_tag(iid) and f'<svg id="ls{item["tag"]}"' in words
    first = re.search(r"1\. Navy polo.*colours measured (#[0-9a-f]{6}) (\d+)%.*width ÷ height in the photo ([\d.]+)", words)
    navy = [int(first[1][i:i + 2], 16) for i in (1, 3, 5)]
    assert max(abs(a - b) for a, b in zip(navy, ImageColor.getrgb(closet.COLOURS["navy"]))) < 30 and int(first[2]) > 80 and 0.6 < float(first[3]) < 1.4
    assert "One plain SVG file" in words and "separate square pictures" not in words
    assert world.studio_pack({"items": ids})["app"] == "photos"
    with pytest.raises(DomainError):
        world.studio_pack({"items": add(world, WEAR[2:] + WEAR[:1]), "app": "claude"})


def test_the_measured_colours_are_the_cloths_and_a_print_is_among_them():
    art = Image.new("RGBA", (300, 300))
    art.paste(Image.new("RGB", (300, 300), (190, 60, 60)), (0, 0), shape(SHIRT, 300, 0.9))
    art.paste((60, 80, 100, 255), (110, 110, 190, 190))
    got = drawings.palette(art)
    assert [c for c, _ in got] == ["#be3c3c", "#3c5064"] and got[0][1] > got[1][1] and sum(p for _, p in got) in range(98, 103)
    assert drawings.palette(art) == got and drawings.palette(Image.new("RGBA", (50, 50))) == [] and drawings.proportions(Image.new("RGBA", (50, 50))) is None


@pytest.mark.scenario("SC-066-12")
def test_a_drawing_is_found_in_a_file_a_page_or_a_whole_answer():
    code = sheet(square(A, 0), square(B, 1))
    page = f"<!DOCTYPE html><html><body><h1>Yours</h1>{code}<script>go()</script></body></html>"
    for text in (code, f'<?xml version="1.0"?>\n<!-- <svg> -->\n{code}', f"Here you go!\n```svg\n{code}\n```\nEnjoy.", page):
        got = read(text, [A, B])
        assert [d.tag for d in got] == [A, B]
        for d in got:
            root = ET.fromstring(d.svg)
            assert root.get("viewBox") == "0 0 1000 1000" and root.get("width") == root.get("height") == "1024" and "path" in d.svg
    # two answers in one paste: the later try counts
    twice = read(code + sheet(square(A, 0, '<rect width="9" height="9"/>')), [A, B])
    assert {d.tag: "rect" in d.svg for d in twice} == {A: True, B: False}


@pytest.mark.scenario("SC-066-12")
def test_what_the_drawings_share_and_how_they_are_moved_survives():
    shared = '<defs><linearGradient id="shade"><stop offset="0" stop-color="#111"/></linearGradient></defs>'
    got = read(sheet(square(A, 0, '<rect fill="url(#shade)" width="9" height="9"/>'), square(B, 1), extra=shared), [A, B])
    assert ['id="shade"' in d.svg for d in got] == [True, False]                          # where it's used
    grouped = sheet(f'<g id="ls{A}">{BODY}</g>', f'<g transform="translate(1000 0)"><g id="ls{B}"><circle r="5" fill="url(#shade)"/></g></g>', extra=shared)
    one, two = read(grouped, [A, B])
    assert "circle" not in one.svg and "circle" in two.svg and "translate(1000 0)" in two.svg and 'id="shade"' in two.svg
    assert ET.fromstring(two.svg).get("viewBox") == "0 0 2000 1000"
    styled = read(f'<svg viewBox="0 0 9 9"><style>.navy{{fill:#123456}} a:hover{{fill:red}}</style><rect class="navy" style="opacity:.5" width="9" height="9"/></svg>', [A])[0].svg
    assert 'fill="#123456"' in styled and 'opacity=".5"' in styled and "<style" not in styled


@pytest.mark.scenario("SC-066-12")
def test_lost_ids_go_by_order_only_when_the_numbers_agree():
    plain = sheet(square("x", 0).replace(' id="lsx"', ""), square("x", 1).replace(' id="lsx"', ""))
    assert [d.tag for d in read(plain, [A, B])] == [A, B]
    assert [d.tag for d in read(plain, [A, B, "a1b2c03"])] == [None, None]
    assert [d.tag for d in read(sheet(BODY), [A])] == [A]


@pytest.mark.scenario("SC-066-13")
def test_only_shapes_get_in():
    nasty = sheet(square(A, 0, f"""{BODY}<script>steal()</script><foreignObject><iframe src="http://evil.example"/></foreignObject>
        <image href="http://evil.example/a.png"/><a href="javascript:steal()"><circle r="1"/></a><use href="http://evil.example/x.svg#a"/>
        <animate attributeName="x" to="1"/><style>@import url(http://evil.example)</style>
        <rect onclick="steal()" width="10" height="10" fill="url(http://evil.example#a)" style="filter:url('//evil.example');fill-opacity:.4"/>
        <g data-x="1" style="background:url(http://evil.example)"><text font-family="Arial">HUGS</text></g>"""))
    svg = read(nasty, [A])[0].svg
    for bad in ("script", "steal", "evil", "foreignObject", "image", "javascript", "animate", "style", "onclick", "data-x"):
        assert bad not in svg, bad
    assert "HUGS" in svg and 'fill-opacity=".4"' in svg
    names = {e.tag.split("}")[1] for e in ET.fromstring(svg).iter()}
    assert names <= {"svg", "path", "use", "rect", "g", "text"}
    heavy = read(sheet(square(A, 0, '<filter id="f"><feTurbulence numOctaves="99999"/><feGaussianBlur stdDeviation="99999 3"/></filter><rect filter="url(#f)"/>')), [A])[0].svg
    assert "99999" not in heavy


@pytest.mark.scenario("SC-066-13")
def test_code_that_would_never_finish_is_refused():
    copies = "".join(f'<g id="a{n}">{f"""<use href="#a{n + 1}"/>""" * 20}</g>' for n in range(9)) + f'<g id="a9">{BODY}</g>'
    loop = '<g id="a"><use href="#a"/></g>'
    patterns = '<pattern id="p" width="1" height="1"><rect fill="url(#p)"/></pattern>'
    for body in (copies, loop, patterns, "<g>" * 60 + "</g>" * 60, "<g>" * 30_000 + "</g>" * 30_000):
        with pytest.raises(Unreadable):
            read(sheet(square(A, 0, body)), [A])
    with pytest.raises(Unreadable):
        read('<svg><!DOCTYPE x [<!ENTITY a "aaaa">]><text>&a;</text></svg>', [A])
    with pytest.raises(Unreadable):
        read("<svg>" + " " * drawings.MAX_CODE + "</svg>", [A])


@pytest.mark.scenario("SC-066-13")
@pytest.mark.parametrize("code, says", [
    ("Sorry, I can't.", "no drawing"), (sheet(square(A, 0))[:200], "stops halfway"), ('<svg viewBox="0 0', "stops halfway"),
    ("<svg>\n<path d='M0", "stops halfway"), ("export default () => <svg className='a'><path strokeWidth={2} /></svg>", "web app"), ("<svg><g></svg>", "mistake in the code"), ("", "no drawing")])
def test_code_that_is_no_drawing_says_what_to_ask_for(code, says):
    with pytest.raises(Unreadable, match=says):
        read(code, [A])


@pytest.mark.scenario("SC-066-14")
def test_a_kept_drawing_says_it_is_one_and_the_photo_stays(world):
    ids = add(world, WEAR[:2])
    pack = world.studio_pack({"items": ids, "app": "claude"})
    got = world.studio_drawings(sheet(*(square(i["tag"], n) for n, i in enumerate(pack["items"]))), pack["id"])["drawings"]
    assert [d["file"] for d in got] == [f"drawing-ls{i['tag']}.png" for i in pack["items"]]
    art = Image.new("RGBA", (1024, 1024))                                                 # what the browser makes of the code
    art.paste(Image.new("RGB", (1024, 1024), closet.COLOURS["navy"]), (0, 0), shape(SHIRT, 1024, 0.9))
    row = world.studio_results(data(art, "PNG"), got[0]["file"], pack["id"])[0]
    assert row["drawn"] and row["hint"] == ids[0] and row["likely"][0]["changes"] == []
    photos = world.studio_pack({"items": ids})
    assert "drawn" not in world.studio_results(data(art, "PNG"), "x.png", photos["id"])[0]
    assert world.studio_results(data(art, "PNG"), "x.png", photos["id"], drawn=True)[0]["drawn"]
    was = world.store.item(ids[0])["photo"]
    world.studio_accept({"rows": [{"item": ids[0], "photo": row["photo"], "picture": row["picture"], "drawn": True}]})
    versions = closet.versions_of(world.store.item(ids[0]))
    assert [v["kind"] for v in versions] == ["photo", "cutout", "drawn"] and versions[-1]["shown"] and world.store.item(ids[0])["photo"] == was
    assert next(t for t in world.studio_home()["things"] if t["id"] == ids[0])["improved"]


@pytest.mark.scenario("SC-066-13")
def test_the_address_for_code_answers_in_words(tmp_path):
    client = app_client(create_app(tmp_path / "d", web_dist=tmp_path / "no-dist"))
    ids = add(client.app.state.world, WEAR[:1])
    pack = client.post("/api/studio/packs", json={"items": ids, "app": "claude"}).json()
    ok = client.post("/api/studio/drawings", json={"pack": pack["id"], "code": sheet(BODY)})
    assert ok.status_code == 200 and len(ok.json()["drawings"]) == 1
    bad = client.post("/api/studio/drawings", json={"pack": pack["id"], "code": "nothing"})
    assert bad.status_code == 422 and "no drawing" in bad.json()["detail"]
    assert client.post("/api/studio/drawings", json={"pack": "pk_no", "code": sheet(BODY)}).status_code == 404
    assert client.post("/api/studio/packs", json={"items": ids, "app": "other"}).status_code == 422


@pytest.mark.scenario("SC-066-12")
def test_the_ways_claude_really_writes_all_work():
    code = sheet(square(A, 0), square(B, 1))
    for text in (f"I drew each as an <svg> with its own id, as in `<svg id=\"ls{A}\">`.\n{code}", f"{code[:300]}\n\nThat stopped. Again:\n{code}",
                 f"Wrap it in <svg> and </svg> if you like.\n{code}"):
        assert [d.tag for d in read(text, [A, B])] == [A, B]
    # what the sheet says about all of its squares
    lined = read(f'<svg viewBox="0 0 2000 1000" fill="none" stroke="#111" opacity=".9">{square(A, 0)}{square(B, 1)}</svg>', [A, B])[1].svg
    assert 'fill="none"' in lined and 'stroke="#111"' in lined
    # shading kept in the first square, or in an empty drawing of its own, and used in the second
    shade = '<defs><linearGradient id="sh"/></defs>'
    for text in (sheet(square(A, 0, shade + BODY), square(B, 1, '<rect fill="url(#sh)"/>')),
                 f'<svg width="0" height="0">{shade}</svg>{square(A, 0)}{square(B, 1, "<rect fill=\'url(#sh)\'/>")}'):
        got = read(text, [A, B])
        assert [d.tag for d in got] == [A, B] and 'id="sh"' in got[1].svg
    # kept in <defs> or as a <symbol>, and shown with <use>
    for name in ("g", "symbol"):
        kept = sheet(f'<defs><{name} id="ls{A}">{BODY}</{name}></defs><use href="#ls{A}"/>')
        svg = read(kept, [A])[0].svg
        assert "<path" in svg.split("<defs", 1)[0] + svg.split("</defs>")[-1]
    # one id mistyped
    assert [d.tag for d in read(sheet(square(A, 0), square("a1b2c0", 1)), [A, B])] == [A, B]
    turned = read(sheet(square(A, 0, '<g transform="scale(-1 1)" transform-origin="500 500" style="transform-box:fill-box"><path id="curl-knit" d="M0 0"/></g>'
                               '<rect fill="var(--c, #456)"/>&nbsp;<style>:root{--c:#456}</style>')), [A])[0].svg
    for part in ('transform="scale(-1 1)"', "transform-origin:500 500", 'id="curl-knit"', 'fill="#456"'):
        assert part in turned


@pytest.mark.scenario("SC-066-13")
@pytest.mark.parametrize("text", [
    "<!--" * 400_000, "<svg " * 300_000, "<svg a=" * 200_000, "<svg>" * 200_000, "</svg>" * 200_000, "<svg>" * 100_000 + "</svg>" * 100_000,
    f"<svg><style>{'a' * 900_000}</style>{BODY}</svg>", f"<svg><style>{'/*' * 400_000}</style>{BODY}</svg>", f"<svg><style>{'{' * 400_000}</style>{BODY}</svg>",
    f"<svg><style>.a{{font-family:{'x' * 390_000}}}</style>{'<g class=\'a\'><path/></g>' * 4000}</svg>",
    "<svg>" + "".join(f'<g id="ls{n:07x}"><path/></g>' for n in range(10_000)) + "</svg>",
    f'<svg viewBox="0 0 {"9" * 400} 10">{BODY}</svg>', f'<svg width="{"9" * 400}">{BODY}</svg>', f'<svg viewBox="0 0 0.{"0" * 309}1 0.{"0" * 309}1">{BODY}</svg>',
    f'<svg><filter id="f"><feTurbulence numOctaves="{"9" * 400}"/></filter>{BODY}</svg>',
    "<svg>" + "".join(f'<g id="a{n}">{f"""<use href="#a{n + 1}"/>""" * 20}</g>' for n in range(8)) + "".join(f'<g id="a{n}"/>' for n in range(8)) + "</svg>",
], ids=lambda t: f"{t[:12]}-{len(t)}")
def test_no_text_keeps_lastseen_busy_or_breaks_it(text):
    since = time.perf_counter()
    try:
        out = sum(len(d.svg) for d in read(text, [A]))
    except Unreadable:
        out = 0
    assert time.perf_counter() - since < 4 and out <= drawings.MAX_OUT


def test_a_mistake_is_named_by_its_line_in_what_was_pasted():
    with pytest.raises(Unreadable, match="near line 6"):
        read("Hi\n<!-- two\nlines -->\n<svg>\n<g>\n</svg>", [A])
