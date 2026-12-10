# SQLake: Executing Idealistic SQL Queries over Tabular Data Lakes

**Data lakes store loose tables without enforcing a consistent schema, making data ingestion easy but exploration and
querying difficult. Users must often combine multiple tools to find the right tables and prepare them for each query. To
address this, we propose a new paradigm in which users explore data lakes by writing so-called idealistic SQL queries
that simply assume an idealized schema. We further present SQLake, a multi-agent framework that executes such idealistic
queries by translating them into cascades of views over the data lake tables. SQLake uses nested loops of agents to
incrementally construct the cascades of views and defines a core set of data lake actions that enable it to interact
with the data lake, including fine-grained retrievers as well as actions to find unionable tables and determine join
paths. Our extensive evaluation on our new IdealisticSQLBench dataset as well as an existing variant of the BIRD
benchmark shows that SQLake vastly outperforms its baselines in terms of accuracy and cost, bringing us closer to our
goal of making data lakes as easy to query as relational databases.**

## Setup

Make sure you have **[Python 3.13](https://www.python.org)** installed.

Create a virtual environment, activate it, install the dependencies, and add the project to the Python path:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=${PYTHONPATH}:./
```

## Structure and Experiments

The implementation of SQLake as well as other library code (e.g., for the benchmark) live in `lib/`.

Scripts for experiments and benchmark creation live in `scripts/`.

The shell commands to create the benchmarks and execute the experiments are in `run.sh`.

## IdealisticSQLBench Dataset

For now, we publish only the development set of IdealisticSQLBench to avoid test set leakage:

`data/datasets/idealisticsqlbench-dev/`

Please reach out for the test set.