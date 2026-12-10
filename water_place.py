"""Place a concore study on sites and generate one runnable sub-study per site.

Usage: python water_place.py STUDY.graphml SOURCE_DIR SITES.json OUT_DIR
"""
import json
import re
import shutil
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"g": "http://graphml.graphdrawing.org/xmlns", "y": "http://www.yworks.com/xml/graphml"}
TEMPLATES = Path(__file__).parent / "templates"
FIRST_PORT = 0x2405
GENERATED_NAME = re.compile(r"R\d+[AB]|IN\d+|OUT\d+")  # names build() uses for the nodes it adds


def label_of(elem, tag, what):
    text = elem.find(f".//y:{tag}", NS)
    if text is None or not (text.text or "").strip():
        raise ValueError(f"{what} {elem.get('id')!r} has no {tag}")
    return text.text.strip()


def read_study(path):
    """Return the nodes as {name: script} and the edges as [(from, to, label)]."""
    root = ET.parse(path).getroot()
    by_id = {}
    for node in root.iter(f"{{{NS['g']}}}node"):
        name, _, source = label_of(node, "NodeLabel", "node").partition(":")
        if name in (n for n, _ in by_id.values()):
            raise ValueError(f"two nodes are named {name!r}")
        by_id[node.get("id")] = (name, source)
    edges = []
    for edge in root.iter(f"{{{NS['g']}}}edge"):
        label = label_of(edge, "EdgeLabel", "edge")
        edges.append((by_id[edge.get("source")][0], by_id[edge.get("target")][0], label))
    return dict(by_id.values()), edges


def check_config(nodes, config):
    """Stop with an error if the config would give a wrong or broken study."""
    sites = config["sites"]
    if config["default_site"] not in sites:
        raise ValueError(f"default_site {config['default_site']!r} is not in sites")
    for node, site in config.get("pins", {}).items():
        if node not in nodes:
            raise ValueError(f"pin for {node!r}, which is not a node in the study")
        if site not in sites:
            raise ValueError(f"{node!r} is pinned to {site!r}, which is not in sites")
    for site, info in sites.items():
        if not info.get("host"):
            raise ValueError(f"site {site!r} has no host")
    clash = sorted(n for n in nodes if GENERATED_NAME.fullmatch(n))
    if clash:
        raise ValueError(f"node names {clash} clash with generated relay names; rename them")


def loops(nodes, edges):
    """Find the loops: sets of nodes that can all reach each other (Tarjan's algorithm).

    A node that is in no loop comes back as a set of its own.
    """
    succ = {n: [d for s, d, _ in edges if s == n] for n in nodes}
    index, low, stack, on_stack, out = {}, {}, [], set(), []

    def visit(n):
        index[n] = low[n] = len(index)
        stack.append(n)
        on_stack.add(n)
        for m in succ[n]:
            if m not in index:
                visit(m)
                low[n] = min(low[n], low[m])
            elif m in on_stack:
                low[n] = min(low[n], index[m])
        if low[n] == index[n]:
            comp = set()
            while True:
                m = stack.pop()
                on_stack.discard(m)
                comp.add(m)
                if m == n:
                    break
            out.append(comp)

    for n in sorted(nodes):
        if n not in index:
            visit(n)
    return out


def place(nodes, edges, pins, default_site):
    """Put each loop on one site. Split it only when its pins name more than one site."""
    site_of = {}
    for comp in loops(nodes, edges):
        pinned = {pins[n] for n in comp if n in pins}
        # Unpinned nodes go to the pinned site (the first by name if pins disagree), else to the default.
        home = sorted(pinned)[0] if pinned else default_site
        for n in comp:
            site_of[n] = pins.get(n, home)
    return site_of


def cut_pairs(edges, site_of):
    """Pair each cross-site edge with its return edge. Each pair becomes one request/reply link."""
    cross = [e for e in edges if site_of[e[0]] != site_of[e[1]]]
    pairs = []
    for fwd in cross:
        back = [b for b in cross if b[0] == fwd[1] and b[1] == fwd[0]]
        if len(back) != 1:
            # shortcut: only one edge out and one edge back. A one-way hand-off or a fan-out
            # between sites needs another relay type.
            raise NotImplementedError(f"cross-site edge {fwd} has no single return edge")
        if back[0] not in [p[0] for p in pairs]:
            pairs.append((fwd, back[0]))
    return pairs


def node_xml(node_id, label):
    return (f'<node id="{node_id}"><data key="d6"><y:ShapeNode>'
            f"<y:NodeLabel>{label}</y:NodeLabel></y:ShapeNode></data></node>")


def edge_xml(edge_id, src, dst, label):
    return (f'<edge id="{edge_id}" source="{src}" target="{dst}"><data key="d10"><y:PolyLineEdge>'
            f"<y:EdgeLabel>{label}</y:EdgeLabel></y:PolyLineEdge></data></edge>")


def write_graph(path, labels, edges):
    """Write a study mkconcore.py can read. labels maps each node name to 'NAME:script'."""
    body = [node_xml(n, labels[n]) for n in labels]
    body += [edge_xml(i, s, d, l) for i, (s, d, l) in enumerate(edges)]
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<graphml xmlns="{NS["g"]}" xmlns:y="{NS["y"]}">'
        '<key for="node" id="d6" yfiles.type="nodegraphics"/>'
        '<key for="edge" id="d10" yfiles.type="edgegraphics"/>'
        f'<graph edgedefault="directed" id="G">{"".join(body)}</graph></graphml>\n')


def relay(template, out_file, **subs):
    text = (TEMPLATES / template).read_text()
    for key, value in subs.items():
        text = text.replace("{{" + key + "}}", str(value))
    out_file.write_text(text)


def build(study, source_dir, config, out_dir):
    nodes, edges = read_study(study)
    check_config(nodes, config)
    missing = sorted(f for f in nodes.values() if f and not (Path(source_dir) / f).is_file())
    if missing:
        raise ValueError(f"source files {missing} are not in {source_dir}")
    if Path(out_dir).exists() and any(Path(out_dir).iterdir()):
        # Writing into an old output would leave stale sites and relays next to the new ones.
        raise ValueError(f"output folder {out_dir} is not empty")
    site_of = place(nodes, edges, config.get("pins", {}), config["default_site"])
    pairs = cut_pairs(edges, site_of)
    cut = {e for pair in pairs for e in pair}

    graphs = {s: ({}, []) for s in set(site_of.values())}
    for n, s in site_of.items():
        graphs[s][0][n] = f"{n}:{nodes[n]}"
    for e in edges:
        if e not in cut:
            graphs[site_of[e[0]]][1].append(e)

    for s in graphs:
        (out_dir / s / "src").mkdir(parents=True, exist_ok=True)

    for i, (fwd, back) in enumerate(pairs, 1):
        # The caller site sends first: its node writes `fwd` and waits for `back`.
        caller, callee = site_of[fwd[0]], site_of[fwd[1]]
        req, rep, end_in, end_out = f"R{i}A", f"R{i}B", f"IN{i}", f"OUT{i}"
        zmq_edge = f"0x{FIRST_PORT + i - 1:x}_Z{i}"

        labels, g = graphs[caller]
        labels[req] = f"{req}:relay_req_{i}.py"
        labels[end_in] = f"{end_in}:"
        g += [(fwd[0], req, fwd[2]), (req, back[1], back[2]), (end_in, req, zmq_edge)]
        relay("relay_req.py", out_dir / caller / "src" / f"relay_req_{i}.py",
              PORT=f"PORT_{end_in}_{req}", PORT_NAME=f"PORT_NAME_{end_in}_{req}",
              HOST=config["sites"][callee]["host"], IN_EDGE=fwd[2], OUT_EDGE=back[2])

        labels, g = graphs[callee]
        labels[rep] = f"{rep}:relay_rep_{i}.py"
        labels[end_out] = f"{end_out}:"
        g += [(rep, fwd[1], fwd[2]), (back[0], rep, back[2]), (rep, end_out, zmq_edge)]
        relay("relay_rep.py", out_dir / callee / "src" / f"relay_rep_{i}.py",
              PORT=f"PORT_{rep}_{end_out}", PORT_NAME=f"PORT_NAME_{rep}_{end_out}",
              IN_EDGE=back[2], OUT_EDGE=fwd[2])

    for s, (labels, g) in graphs.items():
        write_graph(out_dir / s / "study.graphml", labels, g)
        for n in labels:
            if n in nodes and nodes[n]:
                shutil.copy(Path(source_dir) / nodes[n], out_dir / s / "src" / nodes[n])

    latency = config.get("latency_ms")
    print("placement:", ", ".join(f"{n}->{site_of[n]}" for n in sorted(site_of)))
    print(f"loops split across sites: {len(pairs)}"
          + (f" (each adds a network round trip per iteration, {2 * latency} ms at {latency} ms one way)"
             if pairs and latency else ""))
    return site_of, pairs


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    study, source_dir, sites, out_dir = sys.argv[1:]
    try:
        build(study, source_dir, json.loads(Path(sites).read_text()), Path(out_dir))
    except (ValueError, NotImplementedError) as e:
        sys.exit(f"error: {e}")
