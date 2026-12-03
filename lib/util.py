import hashlib
import json
import logging
import os
import pandas as pd
import pathlib
import shutil
import yaml
from hydra.core.hydra_config import HydraConfig

logger = logging.getLogger(__name__)


def get_data_path() -> pathlib.Path:
    path = pathlib.Path(os.path.dirname(__file__)).joinpath("..").joinpath("data").resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_results_path() -> pathlib.Path:
    path = pathlib.Path(os.path.dirname(__file__)).joinpath("..").joinpath("results").resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_benchmark_path() -> pathlib.Path:
    path = get_data_path().joinpath("benchmark").resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_hydra(path: pathlib.Path) -> None:
    output_dir = pathlib.Path(HydraConfig.get().runtime.output_dir)
    target_hydra_dir = path / ".hydra"

    shutil.copytree(output_dir / ".hydra", target_hydra_dir)
    for log_path in sorted(output_dir.glob("*.log")):
        shutil.copyfile(log_path, target_hydra_dir / log_path.name)


def get_run_path(run_prefix: str) -> pathlib.Path:
    override_dirname = HydraConfig.get().job.override_dirname
    override_dirname = override_dirname.replace("/", "-")
    override_dirname_hash = hashlib.sha256(override_dirname.encode("utf-8")).hexdigest()[:8]
    path = get_data_path() / "runs" / f"{run_prefix} {override_dirname[:128]} {override_dirname_hash}"
    if path.is_dir():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def glob_hydra_runs(run_prefix: str) -> pd.DataFrame:
    paths = list(sorted(get_data_path().joinpath("runs").glob(f"{run_prefix}*/")))
    results = pd.DataFrame({"path": paths})

    def posixpath_constructor(loader, node):
        value = loader.construct_sequence(node)
        return str(pathlib.Path(*value))

    yaml.add_constructor(
        "tag:yaml.org,2002:python/object/apply:pathlib._local.PosixPath",
        posixpath_constructor,
        Loader=yaml.SafeLoader,
    )

    def load_hydra_config(run_path: pathlib.Path) -> dict:
        cfg_path = run_path / ".hydra" / "config.yaml"
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    results["config"] = results["path"].apply(load_hydra_config)

    def load_example_results(run_path: pathlib.Path) -> list[dict]:
        path = run_path / "example_results.jsonl"
        example_results = []
        with open(path, "r", encoding="utf-8") as file:
            for line in file:
                example_results.append(json.loads(line))
        return example_results

    results["example_results"] = results["path"].apply(load_example_results)

    def load_hydra_logs(run_path: pathlib.Path, level: str) -> list[str]:
        log_text = list(sorted((run_path / ".hydra").glob("*.log")))[0].read_text(encoding="utf-8")
        lines = [line for line in log_text.split("\n") if f"[{level}]" in line]
        lines = [line[line.index("] - ") + 4:] for line in lines if "] - " in line]
        return lines

    results["warnings"] = results["path"].apply(lambda p: load_hydra_logs(p, "WARNING"))
    results["errors"] = results["path"].apply(lambda p: load_hydra_logs(p, "ERROR"))
    return results


def format_message(message: dict) -> str:
    if "type" not in message:
        return f"# {message['role']}\n\n{message['content']}\n\n\n"

    match message["type"]:
        case "message":
            content = "\n\n".join(c["text"] for c in message["content"])
            return f"# {message['role']}\n\n{content}\n\n\n"
        case "function_call":
            return f"# TOOL CALL\n\n{message["name"]}\n\n\n"
        case "reasoning":
            reasoning = message["summary"][0]["text"] if len(message["summary"]) > 0 else ""
            return f"# REASONING\n\n{reasoning}\n\n\n"
        case "function_call_output":
            return message["output"]
        case _:
            return f"# {json.dumps(message)}\n\n\n"


def format_messages(messages: list[dict]) -> str:
    return "".join(format_message(message) for message in messages)


def sanitize_duckdb_df(df: pd.DataFrame) -> pd.DataFrame:
    try:
        df.map(lambda v: v)
        return df
    except Exception as e:
        logger.warning(f"duckdb dataframe needs sanitization, convert all values to str\nerror: {e}")
        return df.astype(str)


def df_sparsity(df: pd.DataFrame) -> float:
    if df.empty:
        return 0.0
    else:
        return df.isna().mean().mean()
