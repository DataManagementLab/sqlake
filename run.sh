#!/bin/bash
set -e

########################################################################################################################
# IDEALISTICSQLBENCH PREPARATION
########################################################################################################################

python scripts/benchmark/make_clean_lake.py
python scripts/benchmark/make_idealistic_queries.py
python scripts/benchmark/prepare_idealistic_queries_for_checking.py
python scripts/benchmark/gather_idealistic_queries_after_checking.py

python scripts/benchmark/queries_to_markdown.py dataset=idealisticsqlbench-dev
python scripts/benchmark/queries_to_markdown.py dataset=idealisticsqlbench-test

########################################################################################################################
# QCP-DB DATASET PREPARATION
########################################################################################################################

python scripts/prepare_qcpdb_dataset.py

########################################################################################################################
# EXPERIMENTS
########################################################################################################################

dataset=idealisticsqlbench-test
llm_model=gpt-6-luna
n_jobs=50

# result table correctness
python scripts/run.py --multirun exp_name=exacc dataset=$dataset approach=reader,rewriter,sqlake llm_model=$llm_model n_jobs=$n_jobs do_failure_analysis=true "$@"
python scripts/run.py --multirun exp_name=qcpdb dataset=dataset_qcpdb_eval golden_database_suffix=.golden approach=reader,rewriter,sqlake llm_model=$llm_model n_jobs=$n_jobs "$@"
python scripts/gather_accuracy_by_difficulty.py "$@"
python scripts/gather_accuracy_on_qcpdb.py "$@"
python scripts/plot_accuracy_by_difficulty_with_qcpdb.py dataset=$dataset llm_model=$llm_model "$@"

# Query Challenges
python scripts/gather_accuracy_by_required_tables.py "$@"
python scripts/gather_accuracy_by_challenges.py "$@"
python scripts/plot_accuracy_by_challenges.py dataset=$dataset llm_model=$llm_model "$@"

# iterations
python scripts/gather_num_iterations.py "$@"
python scripts/gather_scores_at_iteration.py "$@"
python scripts/plot_iterations.py dataset=$dataset llm_model=$llm_model "$@"

# action calls
python scripts/gather_action_calls.py "$@"
python scripts/gather_action_calls_at_iteration.py "$@"
python scripts/plot_action_calls.py dataset=$dataset llm_model=$llm_model "$@"

# table retrieval and usage
python scripts/gather_retrieval_at_iteration.py "$@"
python scripts/plot_retrieval_at_iteration.py dataset=$dataset llm_model=$llm_model "$@"

# model ablations
python scripts/run.py --multirun exp_name=modelablations dataset=$dataset approach=reader,rewriter,sqlake llm_model=gpt-6-luna,gpt-6.1-sol n_jobs=$n_jobs "$@"
python scripts/gather_model_ablations.py "$@"
python scripts/plot_model_ablations.py dataset=$dataset "$@"

# architecture ablations
python scripts/run.py --multirun exp_name=architectureablations dataset=$dataset approach=sqlake llm_model=$llm_model n_jobs=$n_jobs "$@"
 python scripts/run.py --multirun exp_name=architectureablations dataset=$dataset approach=sqlake llm_model=$llm_model n_jobs=$n_jobs sqlake_disable_artifact_deduplication=true "$@"
python scripts/run.py --multirun exp_name=architectureablations dataset=$dataset approach=sqlake llm_model=$llm_model n_jobs=$n_jobs sqlake_constructor_use_ledger=true "$@"
python scripts/run.py --multirun exp_name=architectureablations dataset=$dataset approach=sqlake llm_model=$llm_model n_jobs=$n_jobs sqlake_max_feedback_iterations=1 "$@"
python scripts/run.py --multirun exp_name=architectureablations dataset=$dataset approach=sqlake llm_model=$llm_model n_jobs=$n_jobs "sqlake_disabled_actions=[search_table,search_value,find_union,find_join_path]" "$@"

python scripts/gather_architecture_ablations.py "$@"
python scripts/plot_architecture_ablations.py dataset=$dataset llm_model=$llm_model "$@"