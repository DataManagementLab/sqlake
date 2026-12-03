import logging
import pathlib
import typing
from matplotlib import pyplot as plt

from lib.approaches.sqlake.actions import (
    ExecuteSQLAction,
    FindJoinPathAction,
    FindUnionAction,
    SearchTableAction,
    SearchValueAction,
)

logger = logging.getLogger(__name__)

COLOR_BLACK = "#000000"
COLOR_GREY = "#777777"
COLOR_WHITE = "#FFFFFF"

COLOR_1A = "#5D85C3"
COLOR_2A = "#009CDA"
COLOR_3A = "#50B695"
COLOR_4A = "#AFCC50"
COLOR_5A = "#DDDF48"
COLOR_6A = "#FFE05C"
COLOR_7A = "#F8BA3C"
COLOR_8A = "#EE7A34"
COLOR_9A = "#E9503E"
COLOR_10A = "#C9308E"
COLOR_11A = "#804597"

LIST_A = (
    COLOR_1A,
    COLOR_2A,
    COLOR_3A,
    COLOR_4A,
    COLOR_5A,
    COLOR_6A,
    COLOR_7A,
    COLOR_8A,
    COLOR_9A,
    COLOR_10A,
    COLOR_11A,
)

LIST_NICE_A = (
    COLOR_1A,
    COLOR_9A,
    COLOR_3A,
    COLOR_7A,
    COLOR_4A,
    COLOR_6A,
    COLOR_2A,
    COLOR_8A,
    COLOR_5A,
    COLOR_10A,
    COLOR_11A,
)

GRADIENT_BLACK_LIGHT = (COLOR_BLACK, "#303030", "#5e5e5e", "#919191", "#c6c6c6")
GRADIENT_1A_LIGHT = (COLOR_1A, "#81a0d0", "#a5bbde", "#c9d6eb", "#edf1f8")
GRADIENT_2A_LIGHT = (COLOR_2A, "#39b2e2", "#71c8ea", "#aadef3", "#e3f4fb")
GRADIENT_3A_LIGHT = (COLOR_3A, "#77c6ad", "#9ed6c4", "#c5e7dc", "#ecf7f3")
GRADIENT_4A_LIGHT = (COLOR_4A, "#c1d777", "#d3e39e", "#e4eec5", "#f6f9ec")
GRADIENT_5A_LIGHT = (COLOR_5A, "#e5e671", "#eced99", "#f4f4c2", "#fbfbeb")
GRADIENT_6A_LIGHT = (COLOR_6A, "#ffe780", "#ffeea4", "#fff5c9", "#fffced")
GRADIENT_7A_LIGHT = (COLOR_7A, "#fac967", "#fbd993", "#fde8be", "#fef7e9")
GRADIENT_8A_LIGHT = (COLOR_8A, "#f29861", "#f6b58e", "#f9d3bb", "#fdf0e8")
GRADIENT_9A_LIGHT = (COLOR_9A, "#ee7769", "#f39e94", "#f8c5bf", "#fdecea")
GRADIENT_10A_LIGHT = (COLOR_10A, "#d55ea7", "#e18cc0", "#edbad9", "#f9e8f2")
GRADIENT_11A_LIGHT = (COLOR_11A, "#9c6eae", "#b898c5", "#d5c1dc", "#f1eaf3")

GRADIENT_1A_DARK = (COLOR_1A, "#486798", "#344a6c", "#1f2c41", "#0a0f16")
GRADIENT_2A_DARK = (COLOR_2A, "#0079aa", "#005779", "#003449", "#001118")
GRADIENT_3A_DARK = (COLOR_3A, "#3e8e74", "#2c6553", "#1b3d32", "#091411")
GRADIENT_4A_DARK = (COLOR_4A, "#889f3e", "#61712c", "#3a441b", "#131709")
GRADIENT_5A_DARK = (COLOR_5A, "#acad38", "#7b7c28", "#4a4a18", "#191908")
GRADIENT_6A_DARK = (COLOR_6A, "#c6ae48", "#8e7c33", "#554b1f", "#1c190a")
GRADIENT_7A_DARK = (COLOR_7A, "#c1912f", "#8a6721", "#533e14", "#1c1507")
GRADIENT_8A_DARK = (COLOR_8A, "#b95f28", "#84441d", "#4f2911", "#1a0e06")
GRADIENT_9A_DARK = (COLOR_9A, "#b53e30", "#812c22", "#4e1b15", "#1a0907")
GRADIENT_10A_DARK = (COLOR_10A, "#9c256e", "#701b4f", "#43102f", "#160510")
GRADIENT_11A_DARK = (COLOR_11A, "#643675", "#472654", "#2b1732", "#0e0811")

GRADIENT_1A = tuple(reversed(GRADIENT_1A_DARK)) + GRADIENT_1A_LIGHT[1:]
GRADIENT_2A = tuple(reversed(GRADIENT_2A_DARK)) + GRADIENT_2A_LIGHT[1:]
GRADIENT_3A = tuple(reversed(GRADIENT_3A_DARK)) + GRADIENT_3A_LIGHT[1:]
GRADIENT_4A = tuple(reversed(GRADIENT_4A_DARK)) + GRADIENT_4A_LIGHT[1:]
GRADIENT_5A = tuple(reversed(GRADIENT_5A_DARK)) + GRADIENT_5A_LIGHT[1:]
GRADIENT_6A = tuple(reversed(GRADIENT_6A_DARK)) + GRADIENT_6A_LIGHT[1:]
GRADIENT_7A = tuple(reversed(GRADIENT_7A_DARK)) + GRADIENT_7A_LIGHT[1:]
GRADIENT_8A = tuple(reversed(GRADIENT_8A_DARK)) + GRADIENT_8A_LIGHT[1:]
GRADIENT_9A = tuple(reversed(GRADIENT_9A_DARK)) + GRADIENT_9A_LIGHT[1:]
GRADIENT_10A = tuple(reversed(GRADIENT_10A_DARK)) + GRADIENT_10A_LIGHT[1:]
GRADIENT_11A = tuple(reversed(GRADIENT_11A_DARK)) + GRADIENT_11A_LIGHT[1:]

COLOR: dict[str, str] = {
    "reader": COLOR_3A,
    "rewriter": COLOR_1A,
    "sqlake": COLOR_9A,
    "gpt-5-nano-2025-08-07": GRADIENT_9A_LIGHT[1],
    "gpt-5-mini-2025-08-07": COLOR_9A,
    "gpt-5-2025-08-07": GRADIENT_9A_DARK[1],
    SearchTableAction.name: COLOR_2A,
    SearchValueAction.name: COLOR_4A,
    FindUnionAction.name: COLOR_5A,
    FindJoinPathAction.name: COLOR_6A,
    ExecuteSQLAction.name: COLOR_7A,
    "search_table only": COLOR_10A,
    "execute_sql only": COLOR_11A,
}

GRADIENT: dict[str, tuple[str, ...]] = {
    "reader": GRADIENT_3A_LIGHT,
    "rewriter": GRADIENT_1A_LIGHT,
    "sqlake": GRADIENT_9A_LIGHT,
}

HATCH: dict[str, str] = {
    "reader": "/////",
    "rewriter": "\\\\\\\\\\",
    "iterative": "xxxxx",
    "sqlake": "xxxxx",
    "gpt-5-nano-2025-08-07": "xxxxx",
    "gpt-5-mini-2025-08-07": "xxxxx",
    "gpt-5-2025-08-07": "xxxxx",
    SearchTableAction.name: "/////",
    SearchValueAction.name: "\\\\\\\\\\",
    FindUnionAction.name: "+++",
    FindJoinPathAction.name: "xxxxx",
    WriteUDFSAction.name: "ooo",
    ExecuteSQLAction.name: "ooo",
    "search_table only": "....",
    "execute_sql only": "***",
}

MARKER: dict[str, str] = {
    "reader": "1",
    "rewriter": "2",
    "sqlake": "x",
}

TEXT: dict[str, str] = {
    "reader": "Retriever-Reader",
    "rewriter": "Retriever-Rewriter",
    "sqlake": "SQLake",
    "execution_accuracy": "Execution Accuracy",
    "cell_level_accuracy": "Cell-level Accuracy",
    "column_recall": "Column Recall",
    "column_precision": "Column Precision",
    "column_f1_score": "Column F1 Score",
    "row_recall": "Row Recall",
    "row_precision": "Row Precision",
    "row_f1_score": "Row F1 Score",
    "query_latency": "Query Latency [s]",
    "query_cost": "Query Cost [USD]",
    "num_tables": "Number of Tables",
    "num_queries": "Number of Queries",
    "num_iterations": "Number of Iterations",
    "calls_per_query": "Calls Per Query",
    "calls_per_iteration": "Calls Per Iteration",
    "retrieval_recall_at_iteration": "Retrieval Recall",
    "retrieval_accuracy_at_iteration": "Ret. Accuracy",
    "used_tables_recall_at_iteration": "Selection Recall",
    "used_tables_accuracy_at_iteration": "Sel. Accuracy",
    "rewriting_iteration": "Feedback Iteration",
    "all": "All Queries",
    "easy": "Easy Queries",
    "medium": "Medium Queries",
    "hard": "Hard Queries",
    "gpt-5-nano-2025-08-07": "GPT-5-Nano",
    "gpt-5-mini-2025-08-07": "GPT-5-Mini",
    "gpt-5-2025-08-07": "GPT-5",
    "gpt-6-luna": "GPT-6-Luna",
    "gpt-6.1-terra": "GPT-6.1-Terra",
    "gpt-6.1-sol": "GPT-6.1-Sol",
    SearchValueAction.name: SearchValueAction.name,
    SearchTableAction.name: SearchTableAction.name,
    FindUnionAction.name: FindUnionAction.name,
    FindJoinPathAction.name: FindJoinPathAction.name,
    ExecuteSQLAction.name: ExecuteSQLAction.name,
    "search_table only": f"{SearchTableAction.name} only",
    "execute_sql only": f"{ExecuteSQLAction.name} only",
}

IDX: dict[str, int] = {
    "reader": 0,
    "rewriter": 1,
    "sqlake": 2,
    "all": 0,
    "easy": 1,
    "medium": 2,
    "hard": 3,
    "gpt-5-nano-2025-08-07": 0,
    "gpt-5-mini-2025-08-07": 1,
    "gpt-5-2025-08-07": 2,
    SearchTableAction.name: 1,
    SearchValueAction.name: 2,
    FindUnionAction.name: 3,
    FindJoinPathAction.name: 4,
    ExecuteSQLAction.name: 5,
    "ALL_ACTIONS_DISABLED": 8,
    "gpt-6-luna": 1,
    "gpt-6.1-terra": 2,
    "gpt-6.1-sol": 3,
    "search_table only": 10,
    "execute_sql only": 11,
}

FONT_SIZE_LARGE: float = 6.0
FONT_SIZE: float = 6.0
FONT_SIZE_SMALL: float = 6.0
FONT_SIZE_TINY: float = 3.5
VALUE_PAD: float = 0.05
LINEWIDTH: float = 0.55


def prepare_plt(width: float = 4.0, height: float = 1.0) -> None:
    plt.style.use("seaborn-v0_8-whitegrid")

    plt.rcParams["figure.figsize"] = (width, height)
    plt.rcParams["font.size"] = FONT_SIZE
    plt.rcParams["hatch.linewidth"] = LINEWIDTH
    plt.rcParams["lines.markersize"] = 3.5
    plt.rcParams["lines.linewidth"] = 1.25
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["ps.fonttype"] = 42  # Also for EPS if needed


def save_plt(path: pathlib.Path) -> None:
    plt.savefig(path)
    plt.clf()


def make_score_yaxis(label: str, axis: typing.Any | None = None, silent: bool = False) -> None:
    ticks = (0, 0.25, 0.5, 0.75, 1.0)
    labels = (f"{ticks[0]}", "", f"{ticks[2]}", "", f"{ticks[4]:.1f}")
    if axis is None:
        if silent:
            plt.yticks(ticks, labels=[""] * len(ticks))
            plt.ylim((0, 1))
        else:
            plt.yticks(ticks, labels)
            plt.ylim((0, 1))
            plt.ylabel(label)
    else:
        if silent:
            axis.set_yticks(ticks, labels=[""] * len(ticks))
            axis.set_ylim((0, 1))
        else:
            axis.set_yticks(ticks, labels)
            axis.set_ylim((0, 1))
            axis.set_ylabel(label)


def score(value: float) -> str:
    return f"{round(value, 2):0.2f}"
