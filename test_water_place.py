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


EXAMPLES = Path(__file__).parent / "examples"
SITES = {"edge": {"host": "10.0.0.1"}, "cloud": {"host": "10.0.0.2"}}


def test_keep_together_builds_one_site_with_no_relays(tmp_path):
    w.build(EXAMPLES / "loop.graphml", EXAMPLES, {"default_site": "edge", "sites": SITES, "pins": {"PZ": "cloud"}},
            tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["cloud"]
    assert not list(tmp_path.rglob("relay_*"))


def test_two_split_loops_get_their_own_relays_and_ports(tmp_path):
    study = tmp_path / "two.graphml"
    w.write_graph(study, {"A": "A:cpymax.py", "B": "B:pmpymax.py", "C": "C:cpymax.py", "D": "D:pmpymax.py"},
                  [("A", "B", "U"), ("B", "A", "Y"), ("C", "D", "V"), ("D", "C", "W")])
    pins = {"A": "edge", "B": "cloud", "C": "edge", "D": "cloud"}
    w.build(study, EXAMPLES, {"default_site": "edge", "sites": SITES, "pins": pins}, tmp_path / "out")
    _, edges = w.read_study(tmp_path / "out" / "cloud" / "study.graphml")
    assert ("R1B", "OUT1", "0x2405_Z1") in edges and ("R2B", "OUT2", "0x2406_Z2") in edges


@pytest.mark.parametrize("config, message", [
    ({"default_site": "edge", "sites": SITES, "pins": {"PZ": "moon"}}, "not in sites"),
    ({"default_site": "edge", "sites": SITES, "pins": {"XX": "cloud"}}, "not a node"),
    ({"default_site": "mars", "sites": SITES}, "default_site"),
    ({"default_site": "edge", "sites": {**SITES, "cloud": {}}}, "has no host"),
])
def test_bad_config_is_rejected(tmp_path, config, message):
    with pytest.raises(ValueError, match=message):
        w.build(EXAMPLES / "loop.graphml", EXAMPLES, config, tmp_path)


def test_node_named_like_a_relay_is_rejected(tmp_path):
    study = tmp_path / "s.graphml"
    w.write_graph(study, {"CZ": "CZ:cpymax.py", "R1A": "R1A:pmpymax.py"}, [("CZ", "R1A", "U"), ("R1A", "CZ", "Y")])
    with pytest.raises(ValueError, match="clash"):
        w.build(study, EXAMPLES, {"default_site": "edge", "sites": SITES}, tmp_path / "out")


def test_duplicate_node_names_and_missing_labels_are_rejected(tmp_path):
    dup = tmp_path / "dup.graphml"
    dup.write_text((EXAMPLES / "loop.graphml").read_text().replace("PZ:pmpymax.py", "CZ:pmpymax.py"))
    with pytest.raises(ValueError, match="two nodes"):
        w.read_study(dup)
    unlabeled = tmp_path / "nolabel.graphml"
    unlabeled.write_text((EXAMPLES / "loop.graphml").read_text().replace("<y:EdgeLabel>U</y:EdgeLabel>", ""))
    with pytest.raises(ValueError, match="no EdgeLabel"):
        w.read_study(unlabeled)


def test_missing_source_file_is_rejected_before_writing(tmp_path):
    with pytest.raises(ValueError, match="not in"):
        w.build(EXAMPLES / "loop.graphml", tmp_path / "empty_src", {"default_site": "edge", "sites": SITES},
                tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_non_empty_output_folder_is_rejected(tmp_path):
    (tmp_path / "old.txt").write_text("from an earlier run")
    with pytest.raises(ValueError, match="not empty"):
        w.build(EXAMPLES / "loop.graphml", EXAMPLES, {"default_site": "edge", "sites": SITES}, tmp_path)
