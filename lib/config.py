import csv
import dataclasses
import logging
import omegaconf
import pathlib

logger = logging.getLogger(__name__)


@dataclasses.dataclass
class RunConfig:
    exp_name: str = omegaconf.MISSING

    dataset: pathlib.Path = omegaconf.MISSING
    # Use this when querying a noisy dataset but the ground truth should be the clean version.
    golden_database_suffix: str = ""

    difficulty_tags_filter: list[str] = dataclasses.field(default_factory=list)

    start_idx: int = 0
    end_idx: int | None = None
    start_lake_idx: int = 0
    end_lake_idx: int | None = None
    n_jobs: int | None = None

    stop_on_failure: bool = False
    show_traces: bool = False
    show_ledger: bool = False
    show_failures: bool = False
    do_failure_analysis: bool = False
    failure_analysis_llm_model: str = "gpt-6.1-sol"
    failure_analysis_llm_reasoning_effort: str = "medium"

    approach: str = omegaconf.MISSING  # "reader" | "rewriter" | "sqlake"

    llm_model: str = "gpt-6.1-sol"
    llm_budget: float = 120.0
    llm_seed: int = 921602812555
    llm_openai_service_tier: str = "default"  # "flex" | "default" | "priority"
    llm_reasoning_effort: str = "medium"  # "low" | "medium" | "high"
    llm_store_traces: bool = False

    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_batch_size: int = 64

    reader_retrieve_k: int = 50  # ablations: more tables lead to better performance, higher costs
    reader_trim_rows: int | None = 30  # necessary to avoid exceeding context window
    reader_trim_cell_chars: int | None = None
    reader_csv_quoting: int = csv.QUOTE_ALL

    rewriter_retrieve_k: int = 50
    rewriter_trim_rows: int | None = 3
    rewriter_trim_cell_chars: int | None = 400
    rewriter_csv_quoting: int = csv.QUOTE_ALL

    sqlake_embs_num_unique_values_per_column: int | None = 100

    sqlake_max_feedback_iterations: int = 5

    sqlake_constructor_max_action_iterations: int = 40
    sqlake_constructor_use_ledger: bool = False

    sqlake_disabled_actions: list[str] = dataclasses.field(default_factory=list)

    sqlake_disable_artifact_deduplication: bool = False

    sqlake_lake_table_preview_trim_rows: int | None = 3
    sqlake_lake_table_preview_trim_cell_chars: int | None = 400
    sqlake_lake_table_preview_csv_quoting: int = csv.QUOTE_MINIMAL

    sqlake_execution_result_preview_trim_rows: int | None = 20
    sqlake_execution_result_preview_trim_cell_chars: int | None = None
    sqlake_execution_result_preview_csv_quoting: int = csv.QUOTE_MINIMAL

    sqlake_action_search_table_column_scores_mixer_p: float = 2.0
    sqlake_action_search_table_k: int = 20

    sqlake_action_find_union_column_scores_mixer_p: float = 0.5
    sqlake_action_find_union_table_level_weight: float = 0.2
    sqlake_action_find_union_column_level_weight: float = 0.8
    sqlake_action_find_union_determine_k_with_binary_search: bool = False
    sqlake_action_find_union_binary_search_min: int = 10
    sqlake_action_find_union_binary_search_max: int = 74
    sqlake_action_find_union_binary_search_probe_width: int = 3
    sqlake_action_find_union_k: int = 20

    sqlake_action_search_value_prefilter_k: int = 200
    sqlake_action_search_value_embs_max_unique_value_per_column: int | None = 500
    sqlake_action_search_value_k: int = 20
    sqlake_action_search_value_per_column_k: int = 5

    sqlake_action_find_join_path_overlap_matrix_column_pairs_k: int = 20
    sqlake_action_find_join_path_limit_rows: int = 1_000
    sqlake_action_find_join_path_determine_join_conditions_max_tries: int = 10

    sqlake_action_find_join_path_joinability_top_k: int = 10
    sqlake_action_find_join_path_joinability_alpha: float = 3.0
    sqlake_action_find_join_path_joinability_hop_penalty: float = 0.0
    sqlake_action_find_join_path_k_paths: int = 3
    sqlake_action_find_join_path_hop_limit: int = 5
    sqlake_action_find_join_path_force_join_graph_rebuild: bool = False
