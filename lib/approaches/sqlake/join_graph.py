from __future__ import annotations

import hashlib
import heapq
import itertools
import json
import logging
import math
import numpy as np
import pandas as pd
import tqdm
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from lib import llms
from lib.approaches.retriever import SBERTEmbeddingFunction
from lib.config import RunConfig
from lib.lake import DataLake
from lib.util import format_messages, get_data_path

logger = logging.getLogger(__name__)

EdgeMeta = Dict[str, object]
AdjList = Dict[str, Dict[str, EdgeMeta]]


class JoinGraph:
    # noinspection PyTypeChecker
    def __init__(self, emb_fun: SBERTEmbeddingFunction, config: RunConfig) -> None:
        self.emb_fun: SBERTEmbeddingFunction = emb_fun
        self.config: RunConfig = config
        self.hop_penalty = (
            self.config.sqlake_action_find_join_path_joinability_hop_penalty
        )

        # data lake-specific, set in prepare
        self.data_lake: DataLake = None
        self.adj: AdjList = None
        self.join_graph_edges: dict = None

    def prepare(self, data_lake: DataLake, trace: dict) -> None:
        self.data_lake = data_lake
        cache_path = self.join_graph_cache_path(self.data_lake)
        cache_path.parent.mkdir(parents=True, exist_ok=True)

        if self.config.sqlake_action_find_join_path_force_join_graph_rebuild or (not cache_path.exists()):
            logger.info("rebuilding join graph")
            adj = build_join_graph(
                tables=self.data_lake.tables,
                emb_fn=self.emb_fun,
                top_k=self.config.sqlake_action_find_join_path_joinability_top_k,
                alpha=self.config.sqlake_action_find_join_path_joinability_alpha,
            )

            assert len(adj) > 0, "build_join_graph produced an empty adjacency list"

            with cache_path.open("w", encoding="utf-8") as file:
                json.dump(adj, file)

            self.adj = defaultdict(dict)
            for src, edges in adj.items():
                for entry in edges:
                    dst, score, cols = entry
                    cost = -math.log(max(score / 2.0, 1e-6))
                    self.adj[src][dst] = {"score": float(score), "cols": tuple(cols), "cost": cost}

        else:
            logger.info("loading cached join graph")
            with open(cache_path, encoding="utf-8") as file:
                raw = json.load(file)

            self.adj = defaultdict(dict)

            for src, edges in raw.items():
                for entry in edges:
                    dst, score, cols = entry
                    cost = -math.log(max(score / 2.0, 1e-6))
                    self.adj[src][dst] = {"score": float(score), "cols": tuple(cols), "cost": cost}

        self.join_graph_edges = {}
        for src, nbrs in self.adj.items():
            edges = []
            for dst, meta in nbrs.items():
                edges.append((dst, float(meta.get("score", 0.0)), meta.get("cols")))
            edges.sort(key=lambda x: x[1], reverse=True)
            self.join_graph_edges[src] = edges

    def join_graph_cache_path(self, data_lake: DataLake) -> Path:
        parts = {
            "data_lake": str(data_lake.path),
            "emb_fun": self.config.embedding_model,
            "sqlake_action_find_join_path_joinability_top_k": self.config.sqlake_action_find_join_path_joinability_top_k,
            "sqlake_action_find_join_path_joinability_alpha": self.config.sqlake_action_find_join_path_joinability_alpha,
            "tables": sorted(t.name for t in data_lake.tables),
        }
        key = hashlib.sha256(json.dumps(parts, sort_keys=True).encode("utf-8")).hexdigest()
        return get_data_path() / "join_graph_cache" / f"{key}.json"

    def neighbors(self, node: str) -> Iterable[Tuple[str, EdgeMeta]]:
        return self.adj.get(node, {}).items()

    def edge_score(self, src: str, dst: str) -> float:
        return self.adj.get(src, {}).get(dst, {}).get("score", 0.0)

    def shortest_path(self, src, dst, hop_limit=4):
        pq = [(0.0, 0, src, [src])]  # (acc_cost, hops, node, path)
        best = {(src, 0): 0.0}

        while pq:
            cost, hops, node, path = heapq.heappop(pq)
            if node == dst:
                return path, cost
            if hops >= hop_limit:
                continue

            for nbr, meta in self.neighbors(node):
                step_cost = meta["cost"] + self.hop_penalty
                new_cost = cost + step_cost
                state = (nbr, hops + 1)
                if new_cost < best.get(state, math.inf):
                    best[state] = new_cost
                    heapq.heappush(pq, (new_cost, hops + 1, nbr, path + [nbr]))

        return [], math.inf

    def explain(self, path: List[str]) -> str:
        bits = []
        for a, b in zip(path, path[1:]):
            meta = self.adj[a][b]
            col_a, col_b = meta["cols"]
            bits.append(f"{a}.{col_a} = {b}.{col_b} (Ω={meta['score']:.3f})")
        return "  →  ".join(bits) if bits else "(no path)"

    def k_shortest_paths(
            self,
            src: str,
            dst: str,
            k: int = 3,
            hop_limit: int = 4,
    ) -> List[Tuple[List[str], float]]:
        first_path, first_cost = self.shortest_path(src, dst, hop_limit)
        if not first_path:
            return []

        paths = [(first_path, first_cost)]
        cand_heap = []

        for spur_idx in range(0, len(first_path) - 1):
            spur_node = first_path[spur_idx]
            root_path = first_path[:spur_idx]

            removed = []
            for path, _ in paths:
                if len(path) > spur_idx and path[:spur_idx] == root_path:
                    if spur_idx == 0:
                        u, v = path[0], path[1]
                    else:
                        u, v = path[spur_idx - 1], path[spur_idx]
                    meta = self.adj[u].pop(v, None)
                    if meta:
                        removed.append((u, v, meta))

            spur_tail, spur_cost = self.shortest_path(spur_node, dst, hop_limit - len(root_path))
            if spur_tail:
                total_path = root_path + spur_tail
                root_cost = sum(self.adj[a][b]["cost"] + self.hop_penalty for a, b in zip(root_path, root_path[1:]))
                total_cost = root_cost + spur_cost
                heapq.heappush(cand_heap, (total_cost, total_path))

            for u, v, meta in removed:
                self.adj[u][v] = meta

        k_paths = [paths[0]]
        accepted = {tuple(first_path)}
        while cand_heap and len(k_paths) < k:
            cost, path = heapq.heappop(cand_heap)
            tpath = tuple(path)
            if tpath in accepted:
                continue
            k_paths.append((path, cost))
            accepted.add(tpath)
            for spur_idx in range(0, len(path) - 1):
                spur_node = path[spur_idx]
                root_path = path[:spur_idx]

                removed = []
                for p, _ in k_paths:
                    if len(p) > spur_idx and p[:spur_idx] == root_path:
                        if spur_idx == 0:
                            u, v = p[0], p[1]
                        else:
                            u, v = p[spur_idx - 1], p[spur_idx]
                        meta = self.adj[u].pop(v, None)
                        if meta:
                            removed.append((u, v, meta))

                spur_tail, spur_cost = self.shortest_path(spur_node, dst, hop_limit - len(root_path))
                if spur_tail:
                    new_path = root_path + spur_tail
                    root_cost = sum(self.adj[a][b]["cost"] + self.hop_penalty for a, b in zip(root_path, root_path[1:]))
                    heapq.heappush(cand_heap, (root_cost + spur_cost, new_path))

                for u, v, meta in removed:
                    self.adj[u][v] = meta

        return k_paths


def jaccard_sets(set1: set, set2: set) -> float:
    if not set1 or not set2:
        return 0.0
    inter = len(set1 & set2)
    if inter == 0:
        return 0.0
    return inter / len(set1 | set2)


def schema_string(table_name: str, col_name: str, all_cols: list[str]) -> str:
    context = (
        f"Table: {table_name}\nColumn: {col_name}\nOther Columns: {', '.join([c for c in all_cols if c != col_name])}"
    )
    return context


def build_join_graph(
        tables: list,
        emb_fn,
        top_k: int = 10,
        alpha: float = 3.0,
):
    column_meta, schema_txts = {}, []
    for tbl in tqdm.tqdm(tables, "O(len(tables))"):
        for col in tbl.dataframe.columns:
            s = tbl.dataframe[col].dropna()
            values_set = set(s.unique().tolist())
            txt: str = schema_string(tbl.name, col, tbl.dataframe.columns)
            schema_txts.append(txt)

            column_meta[(tbl.name, col)] = {
                "values_set": values_set,
                "uniqueness": len(values_set) / len(s) if len(s) else 0.0,
                "schema_text": txt,
            }

    for (k, meta), emb in zip(column_meta.items(), emb_fn(schema_txts)):
        meta["embedding"] = emb

    table_scores = defaultdict(list)
    # for t1, t2 in tqdm.tqdm(
    #    islice(combinations(tables, 2), 5),
    #    "O(len(tables) ** 2)",
    #    total=5
    # ):
    for t1, t2 in tqdm.tqdm(itertools.combinations(tables, 2), "O(len(tables) ** 2)", total=len(tables) ** 2):
        pair_scores: list[tuple[float, str, str]] = []
        omega_ij = 0.0

        for c1, c2 in itertools.product(t1.dataframe.columns, t2.dataframe.columns):
            m1, m2 = column_meta[(t1.name, c1)], column_meta[(t2.name, c2)]

            schema_sim = float(np.dot(m1["embedding"], m2["embedding"]))
            inst_sim = float(jaccard_sets(m1["values_set"], m2["values_set"]))
            key_score = float(max(m1["uniqueness"], m2["uniqueness"]))

            final = float((schema_sim + inst_sim) * key_score)

            if final > 0:
                pair_scores.append((final, c1, c2))
                omega_ij = max(omega_ij, final)

        if not pair_scores:
            continue

        top_pairs = heapq.nlargest(top_k, pair_scores, key=lambda x: x[0])

        best_final, best_c1, best_c2 = top_pairs[0]

        table_scores[t1.name].append((t2.name, float(omega_ij), [best_c1, best_c2]))
        table_scores[t2.name].append((t1.name, float(omega_ij), [best_c2, best_c1]))

    for tbl in tqdm.tqdm(table_scores, "O(len(table_scores))"):
        table_scores[tbl].sort(key=lambda edge: edge[1], reverse=True)

    return table_scores


def evaluate_join_key(
        df_a: pd.DataFrame,
        col_a: str,
        df_b: pd.DataFrame,
        col_b: str,
        w_score: float,
        alpha: int = 3,
) -> dict:
    """Join the two columns, then score the key by post-join fan-out."""
    a_key = df_a[col_a].astype(str)
    b_key = df_b[col_b].astype(str)

    joined = (
        df_a.assign(_key=a_key)
        .dropna(subset=["_key"])
        .merge(df_b.assign(_key=b_key).dropna(subset=["_key"]), on="_key", how="inner", suffixes=("_a", "_b"))
    )
    rows_joined = len(joined)
    if rows_joined == 0:
        return {
            "rows_joined": 0,
            "fanout_factor": float("inf"),
            "score": 0.0,
        }

    distinct_a = joined["_key"].nunique()
    fanout = rows_joined / distinct_a

    score = w_score / (1 + fanout) ** alpha

    return {
        "rows_joined": rows_joined,
        "fanout_factor": fanout,
        "score": score,
    }


def _col_value_set(df: pd.DataFrame, col: str) -> set[str]:
    s = df[col]
    # normalize to strings, drop nulls/empties
    vals = s.dropna().astype(str).map(lambda x: x.strip()).tolist()
    return {v for v in vals if v != ""}


def instance_overlap(set_a: set[str], set_b: set[str]) -> float:
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a.intersection(set_b))
    denom = min(len(set_a), len(set_b))
    return float(inter / denom) if denom > 0 else 0.0


def find_best_join_paths(
        graph: JoinGraph,
        data_lake,
        src: str,
        dst: str,
        k_paths: int = 30,
        hop_limit: int = 5,
) -> List[Dict[str, Any]]:
    """
    For each candidate path: attach overlap matrices for each adjacent table pair.
    Each matrix contains overlap in [0,1] for every (col_left, col_right) pair.
    """

    name2tbl = {t.name: t for t in data_lake.tables}

    # cache value sets so we don't recompute for same (table,col) across many plans
    value_set_cache: Dict[Tuple[str, str], set[str]] = {}

    def get_values(table: str, col: str) -> set[str]:
        key = (table, col)
        if key in value_set_cache:
            return value_set_cache[key]
        df = name2tbl[table].dataframe
        vs = _col_value_set(df, col)
        value_set_cache[key] = vs
        return vs

    plans: List[Dict[str, Any]] = []

    for path, g_cost in graph.k_shortest_paths(src, dst, k=k_paths, hop_limit=hop_limit):
        # build overlap matrices for each adjacent edge
        edge_mats = []

        ok = True
        for left, right in zip(path, path[1:]):
            if left not in name2tbl or right not in name2tbl:
                ok = False
                break

            df_l = name2tbl[left].dataframe
            df_r = name2tbl[right].dataframe
            left_cols = list(df_l.columns)
            right_cols = list(df_r.columns)

            right_sets = [get_values(right, c) for c in right_cols]

            nonzero: List[Tuple[int, int, float]] = []
            for i, c_l in enumerate(left_cols):
                set_l = get_values(left, c_l)
                if not set_l:
                    continue
                for j, set_r in enumerate(right_sets):
                    ov = instance_overlap(set_l, set_r)
                    if ov > 0.0:
                        nonzero.append((i, j, ov))

            edge_mats.append(
                {
                    "left_table": left,
                    "right_table": right,
                    "left_cols": left_cols,
                    "right_cols": right_cols,
                    "nonzero": nonzero,
                }
            )

        if not ok:
            continue

        plans.append(
            {
                "path": path,
                "graph_cost": float(g_cost),
                "edge_overlap_matrices": edge_mats,
            }
        )

    plans.sort(key=lambda p: p["graph_cost"])
    return plans


def _topk_from_join_map(  # ORIGINAL
        join_map: dict,
        tbl_left: str,
        tbl_right: str,
        k: int = 6,
) -> list[tuple[str, str, float]]:
    """Fast lookup of up to k column pairs that were cached during preprocessing.

    Returns a list of (col_left, col_right, inst_score), already
    ordered best-to-worst."""

    for other, _omega, pairs in join_map.get(tbl_left, []):
        if other == tbl_right:
            return [(colL, colR, inst) for inst, colL, colR in pairs[:k]]
    return []


def choose_join_plan_via_llm(
        user_query: str,
        plans: List[Dict[str, Any]],
        config: RunConfig,
        trace: dict,
) -> Dict[str, Any] | None:
    """
    LLM selects the best path AND the join keys for each edge, using only schemas.

    Expected STRICT JSON:
    {
      "selected_index": 1,
      "join_keys": [
        {"left_table":"A","right_table":"B","left_col":"...","right_col":"..."},
        ...
      ],
      "reason": "..."
    }
    """
    if not plans:
        return None

    plan_descriptions = []
    for i, p in enumerate(plans, 1):
        edges_txt = []
        for e in p["edge_overlap_matrices"]:
            edges_txt.append(
                f"EDGE: {e['left_table']} -> {e['right_table']}\n"
                f"left_cols: {e['left_cols']}\n"
                f"right_cols: {e['right_cols']}\n"
                f"nonzero_overlaps (COO triples i,j,val): {e['nonzero']}\n"
            )

        plan_descriptions.append(
            f"PLAN #{i}\n"
            f"Path: {' -> '.join(p['path'])}\n"
            f"Graph cost: {p['graph_cost']:.3f}\n"
            f"Edge overlap matrices:\n" + "\n".join(edges_txt)
        )

    plans_block = "\n\n".join(plan_descriptions)

    response_schema = """
{
  "selected_index": 1,
  "join_keys": [
    {
      "left_table": "A",
      "right_table": "B",
      "left_col": "col_in_A",
      "right_col": "col_in_B"
    }
  ],
  "reason": "short explanation why this plan and these keys best match the user query"
}
""".strip()

    prompt = f"""
You are an expert in SQL and relational data modelling.

You are given:
- A user SQL snippet that likely joins the wrong tables/keys.
- Several candidate JOIN PATHS (table sequences).
- For every adjacent table pair, you are given a SPARSE instance-overlap matrix in COO format:
  nonzero_overlaps is a list of triples (i, j, v) where:
    i indexes left_cols, j indexes right_cols, and v in (0,1] is the instance overlap score.
  All omitted pairs have overlap 0. You are not allowed to use the omitted pairs.

Your task:
1) Choose the best PLAN that matches the intent of the user query.
2) For the chosen plan, choose ONE join key pair for EACH adjacent table edge in the path.
   - Prefer key pairs with high overlap, but also ensure they make semantic sense for the query.
   - Use table names EXACTLY as they appear in the path.
3) Return ONLY a JSON object (no markdown, no extra text).

User query:
----------------
{user_query}
----------------

Candidate plans:
=====================
{plans_block}

Respond in STRICT JSON only, like this:
{response_schema}
""".strip()

    messages = [
        {"role": "system", "content": "Return only strict JSON. No extra text."},
        {"role": "user", "content": prompt},
    ]

    logger.info(f"join condition selection prompt:\n\n{format_messages(messages)}")

    request_payload = {
        "model": config.llm_model,
        "reasoning": {"effort": config.llm_reasoning_effort, "summary": "auto"},
        "text": {"format": {"type": "json_object"}},
        "input": messages,
    }

    response = llms.execute(request_payload, budget=None)
    trace.setdefault("responses", []).append(response)
    assert "output" in response, f"LLM request failed: {response}"

    content = response["output"][-1]["content"][-1]["text"]

    try:
        data = json.loads(content)
        if not isinstance(data, dict):
            return None
        return data
    except Exception as e:
        logger.error(f"Failed to parse LLM response: {e}")
        logger.debug("Raw content:", response)
        return None


def apply_join_plan_keys(
        data_lake, selected_path: List[str], join_keys: List[Dict[str, str]]
) -> Optional[pd.DataFrame]:
    """
    Applies joins in order using the LLM-chosen keys. Returns joined DF or None if invalid/empty.
    Expects join_keys to contain entries for each edge (path[i] -> path[i+1]).
    """
    name2tbl = {t.name: t for t in data_lake.tables}
    if not selected_path:
        return None

    # Build edge->(colL,colR)
    key_map = {}
    for jk in join_keys:
        lt = jk.get("left_table")
        rt = jk.get("right_table")
        lc = jk.get("left_col")
        rc = jk.get("right_col")
        if not (isinstance(lt, str) and isinstance(rt, str) and isinstance(lc, str) and isinstance(rc, str)):
            return None
        key_map[(lt, rt)] = (lc, rc)

    current_df = name2tbl[selected_path[0]].dataframe.copy()

    for left, right in zip(selected_path, selected_path[1:]):
        if (left, right) not in key_map:
            return None
        col_l, col_r = key_map[(left, right)]

        # schema validation against actual dfs
        if col_l not in name2tbl[left].dataframe.columns:
            return None
        if col_r not in name2tbl[right].dataframe.columns:
            return None

        try:
            current_df = current_df.merge(
                name2tbl[right].dataframe, left_on=col_l, right_on=col_r, how="inner", suffixes=("", f"_{right}")
            )
        except Exception:
            return None

        if current_df.empty:
            return None

    return current_df
