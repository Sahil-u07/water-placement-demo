from pathlib import Path

import pytest

import water_place as w

LOOP = [("CZ", "PZ", "U"), ("PZ", "CZ", "Y")]
NODES = {"CZ": "cpymax.py", "PZ": "pmpymax.py"}


def test_loops_finds_cycle_and_singletons():
    nodes = {**NODES, "LOG": "log.py"}
    comps = w.loops(nodes, LOOP + [("PZ", "LOG", "L")])
    assert {"CZ", "PZ"} in comps and {"LOG"} in comps


def test_unpinned_member_follows_its_loop():
    site_of = w.place(NODES, LOOP, {"PZ": "cloud"}, "edge")
    assert site_of == {"CZ": "cloud", "PZ": "cloud"}
    assert w.cut_pairs(LOOP, site_of) == []


def test_conflicting_pins_split_the_loop_once():
    site_of = w.place(NODES, LOOP, {"CZ": "edge", "PZ": "cloud"}, "edge")
    assert w.cut_pairs(LOOP, site_of) == [(LOOP[0], LOOP[1])]


def test_one_way_cross_edge_is_rejected():
    nodes = {**NODES, "LOG": "log.py"}
    edges = LOOP + [("PZ", "LOG", "L")]
    site_of = w.place(nodes, edges, {"LOG": "edge", "PZ": "cloud"}, "edge")
    with pytest.raises(NotImplementedError):
        w.cut_pairs(edges, site_of)


def test_build_writes_relays_with_peer_host(tmp_path):
    here = Path(__file__).parent / "examples"
    config = {"default_site": "edge", "sites": {"edge": {"host": "10.0.0.1"}, "cloud": {"host": "10.0.0.2"}},
              "pins": {"CZ": "edge", "PZ": "cloud"}}
    w.build(here / "loop.graphml", here, config, tmp_path)
    req = (tmp_path / "edge" / "src" / "relay_req_1.py").read_text()
    assert "tcp://10.0.0.2:" in req and "{{" not in req
    assert "{{" not in (tmp_path / "cloud" / "src" / "relay_rep_1.py").read_text()
    nodes, edges = w.read_study(tmp_path / "cloud" / "study.graphml")
    assert nodes["OUT1"] == "" and ("R1B", "OUT1", "0x2405_Z1") in edges
