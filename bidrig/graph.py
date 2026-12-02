"""Retrospective co-bidding network. Group evidence is excluded from model inputs."""
from collections import Counter, defaultdict
from itertools import combinations

import networkx as nx
import numpy as np
import pandas as pd

from .features import AFFILIATIONS, affiliation_registry


def build_graph(events, companies):
    registry = affiliation_registry(companies)
    counts, shared, wins = Counter(), Counter(), defaultdict(Counter)
    for e in events:
        counts.update(e.bidders)
        for pair in combinations(e.bidders, 2):
            shared[pair] += 1
            if e.winner in pair:
                wins[pair][e.winner] += 1
    graph = nx.Graph()
    graph.add_nodes_from(companies.company_id)
    for (a, b), n in sorted(shared.items()):
        attrs = [k for k, x, y in zip(AFFILIATIONS, registry[a], registry[b]) if x and x == y]
        frequency = n / (counts[a] + counts[b] - n)
        # Shrink imbalances observed in a handful of joint appearances.
        asymmetry = abs(wins[a, b][a] - wins[a, b][b]) / (n + 5)
        weight = frequency + .22 * bool(attrs) + .22 * asymmetry
        graph.add_edge(a, b, weight=weight, count=n, frequency=frequency, attrs=attrs,
                       asymmetry=asymmetry)
    return graph


def find_groups(graph, events, seed=2026):
    # Filter incidental market contacts before community detection.
    edges = [(a, b) for a, b, d in graph.edges(data=True)
             if d["count"] >= 4 and d["weight"] >= .19]
    if not edges:
        return []
    core = nx.Graph()
    for a, b in sorted(tuple(sorted(pair)) for pair in edges):
        core.add_edge(a, b, **graph[a][b])
    candidates = []
    labels = {"director": "директор", "address": "адрес", "phone": "телефон"}
    for members in nx.community.louvain_communities(core, weight="weight", seed=seed):
        sub = core.subgraph(members)
        links = sorted(((min(a, b), max(a, b), v) for a, b, v in sub.edges(data=True)),
                       key=lambda edge: (-edge[2]["weight"], edge[:2]))
        a, b, d = links[0]
        n = sum(len(members.intersection(e.bidders)) >= 2 for e in events)
        evidence = [f"Совместное участие двух или более членов группы в {n} закупках.",
                    f"{a} и {b} встречались в {d['count']} закупках "
                    f"({d['frequency']:.0%} от всех закупок с участием хотя бы одной из них)."]
        for x, y, edge in links:
            if edge["attrs"]:
                attrs = ", ".join(labels[k] for k in edge["attrs"])
                evidence.append(f"У {x} и {y} совпадают реквизиты ({attrs}).")
                break
        x, y, edge = max(links, key=lambda link: link[2]["asymmetry"])
        evidence.append(f"Асимметрия побед {x} и {y} в совместных закупках "
                        f"с учётом размера выборки — {edge['asymmetry']:.0%}.")
        score = np.mean([v["weight"] for _, _, v in links]) * np.sqrt(nx.density(sub))
        candidates.append(dict(members=sorted(members), score=float(min(1, score)),
                               n_shared_tenders=n, evidence=evidence))
    candidates.sort(key=lambda g: (-g["score"], g["members"]))
    for i, group in enumerate(candidates, 1):
        group["group_id"] = f"G{i:02d}"
    return candidates


def company_scores(bids, companies, scores, groups):
    exposure = bids.merge(scores[["tender_id", "risk_score"]], on="tender_id", validate="many_to_one")
    stats = exposure.groupby("bidder_id").agg(n_bids=("tender_id", "size"), n_wins=("is_winner", "sum"),
                                               risk_total=("risk_score", "sum"))
    result = companies[["company_id", "name"]].join(stats, on="company_id")
    result[["n_bids", "n_wins"]] = result[["n_bids", "n_wins"]].fillna(0).astype(int)
    result["win_rate"] = result.n_wins.div(result.n_bids.replace(0, np.nan)).fillna(0)
    result["risk_score"] = result.risk_total.fillna(0).div(result.n_bids.replace(0, np.nan)).fillna(0)
    membership = {m: g["group_id"] for g in groups for m in g["members"]}
    result["group_id"] = result.company_id.map(membership).fillna("")
    cols = ["company_id", "name", "risk_score", "n_bids", "n_wins", "win_rate", "group_id"]
    return result[cols].sort_values(["risk_score", "company_id"], ascending=[False, True])

