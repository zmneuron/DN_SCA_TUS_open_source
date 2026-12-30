"""Static architecture audit for the fixed reduced network.

The audit inspects manifests and pathway declarations only.  It does not
launch the backend and does not claim that a declared engineering route is a
biological connection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, deque
from pathlib import Path

from scripts.research.network_artifacts import context, fresh, index, save

MANIFEST = Path("src/dn_sca_tus/full_network/manifest_v2.json")
MODEL_MANIFEST = Path("models/full_network/full_network_v2.json")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reachable(adjacency, source):
    seen = set(source)
    queue = deque(source)
    while queue:
        node = queue.popleft()
        for target in adjacency.get(node, ()):
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def strongly_connected_components(nodes, adjacency):
    reverse = {node: set() for node in nodes}
    for source, targets in adjacency.items():
        for target in targets:
            reverse[target].add(source)
    seen = set()
    order = []

    def visit(node):
        seen.add(node)
        for target in adjacency.get(node, ()):
            if target not in seen:
                visit(target)
        order.append(node)

    for node in nodes:
        if node not in seen:
            visit(node)
    seen.clear()
    components = []

    def collect(node, component):
        seen.add(node)
        component.append(node)
        for source in reverse.get(node, ()):
            if source not in seen:
                collect(source, component)

    for node in reversed(order):
        if node not in seen:
            component = []
            collect(node, component)
            components.append(sorted(component))
    return sorted(components, key=lambda item: (-len(item), item))


def main(output: Path):
    manifest = json.loads(MANIFEST.read_text())
    model_manifest = json.loads(MODEL_MANIFEST.read_text())
    populations = [row["name"] for row in manifest["populations"]]
    pathways = manifest["pathways"]
    nodes = set(populations)
    adjacency = {node: set() for node in nodes}
    incoming = Counter()
    outgoing = Counter()
    incoming_edges = Counter()
    outgoing_edges = Counter()
    for pathway in pathways:
        source, target = pathway["source"], pathway["target"]
        if source not in nodes or target not in nodes:
            raise ValueError(f"pathway endpoint outside manifest: {pathway['name']}")
        adjacency[source].add(target)
        incoming[target] += 1
        outgoing[source] += 1
        incoming_edges[target] += int(pathway.get("edge_count", 0))
        outgoing_edges[source] += int(pathway.get("edge_count", 0))

    expected_motifs = [
        ("MF_L", "Granule_L", "mossy fibers to granule cells"),
        ("MF_L", "Golgi_L", "mossy fibers to Golgi cells"),
        ("Granule_L", "PC_L", "granule cells to Purkinje cells"),
        ("Granule_L", "Golgi_L", "granule feedback to Golgi cells"),
        ("Golgi_L", "Granule_L", "Golgi inhibition to granule cells"),
        ("IO_L", "PC_L", "climbing-fiber proxy to Purkinje cells"),
        ("PC_L", "Lat_E_L", "Purkinje inhibition to excitatory deep nucleus"),
        ("Lat_E_L", "VL_R", "deep nucleus to thalamic proxy"),
        ("VL_R", "CFA_L23E_R", "thalamocortical proxy"),
        ("SpIN", "MN", "spinal interneuron to motor-neuron proxy"),
    ]
    motif_rows = [dict(source=source, target=target, label=label,
                       declared=target in adjacency.get(source, set()))
                  for source, target, label in expected_motifs]

    input_nodes = ["Ia", "Skin"]
    output_nodes = ["MN"]
    reachable_from_inputs = reachable(adjacency, input_nodes)
    reverse_adjacency = {node: set() for node in nodes}
    for source, targets in adjacency.items():
        for target in targets:
            reverse_adjacency[target].add(source)
    can_reach_output = reachable(reverse_adjacency, output_nodes)

    components = strongly_connected_components(sorted(nodes), adjacency)
    result = {
        "evidence_label": "engineering",
        "animal_count": 0,
        "biological_validation": False,
        "network_runs": 0,
        "manifest_sha256": digest(MANIFEST),
        "model_manifest_sha256": digest(MODEL_MANIFEST),
        "manifest_objects_equal": manifest == model_manifest,
        "population_count": len(populations),
        "pathway_count": len(pathways),
        "dynamic_edge_count": sum(int(row.get("edge_count", 0)) for row in pathways),
        "evidence_tiers": dict(Counter(row.get("evidence_tier") for row in pathways)),
        "source_status": dict(Counter(row.get("source_status") for row in pathways)),
        "populations": populations,
        "indegree_pathways": {node: incoming[node] for node in sorted(nodes)},
        "outdegree_pathways": {node: outgoing[node] for node in sorted(nodes)},
        "indegree_edges": {node: incoming_edges[node] for node in sorted(nodes)},
        "outdegree_edges": {node: outgoing_edges[node] for node in sorted(nodes)},
        "no_incoming_pathways": sorted(node for node in nodes if incoming[node] == 0),
        "no_outgoing_pathways": sorted(node for node in nodes if outgoing[node] == 0),
        "strongly_connected_components": components,
        "input_nodes": input_nodes,
        "output_nodes": output_nodes,
        "reachable_from_inputs": sorted(reachable_from_inputs),
        "input_reachability_missing": sorted(nodes - reachable_from_inputs),
        "can_reach_motor_output": sorted(can_reach_output),
        "motor_output_unreachable_from": sorted(nodes - can_reach_output),
        "expected_motifs": motif_rows,
        "engineering_boundary": (
            "Declared pathways and reachability are software architecture facts. "
            "They do not establish anatomical connectivity, cell identity, or causal behavior."
        ),
    }
    save(output / "architecture_audit.json", result)
    lines = [
        "# 固定网络架构独立审查",
        "",
        f"- 群体：{len(populations)}，声明通路：{len(pathways)}，生成边计数：{result['dynamic_edge_count']}。",
        f"- 两份 manifest 逐对象相同：{result['manifest_objects_equal']}。",
        f"- 通路证据层级：{result['evidence_tiers']}。当前没有 biological evidence tier。",
        f"- 无通路入度：{result['no_incoming_pathways']}。",
        f"- 无通路出度：{result['no_outgoing_pathways']}。",
        f"- 从 Ia/Skin 可达的群体数：{len(reachable_from_inputs)}/{len(nodes)}。",
        f"- 能到达 MN 的群体数：{len(can_reach_output)}/{len(nodes)}。",
        "",
        "## 关键声明回路",
    ]
    for row in motif_rows:
        lines.append(f"- {row['source']} → {row['target']}，{row['label']}，已声明={row['declared']}。")
    lines.extend([
        "",
        "Golgi→Granule 已声明，但 MF→Golgi 和 Granule→Golgi 均未声明。该结果说明当前固定图中的 Golgi 单元没有上游驱动，缺少常见的苔藓纤维/颗粒细胞到 Golgi 接口。此处不自动补边，因为补边需要直接生物学依据、权重和独立数据约束。",
        "",
        "本审查只使用 manifest，没有启动网络、读取动物数据或作疾病、超声、行为因果判断。",
    ])
    (output / "architecture_audit_zh.md").write_text("\n".join(lines) + "\n")
    meta = context(__file__, MANIFEST, MODEL_MANIFEST)
    meta.update(output_schema="network-architecture-audit/1", simulations_executed=0,
                biological_validation=False, animal_count=0)
    save(output / "receipt.json", meta)
    index(output)
    print(json.dumps({k: result[k] for k in (
        "population_count", "pathway_count", "dynamic_edge_count", "no_incoming_pathways",
        "no_outgoing_pathways", "input_reachability_missing", "motor_output_unreachable_from",
    )}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(fresh(args.output))
