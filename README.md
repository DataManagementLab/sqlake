# SQLake: Executing Idealistic SQL Queries over Tabular Data Lakes

## Setup

Make sure you have **[Python 3.13](https://www.python.org)** installed.

Create a virtual environment, activate it, install the dependencies, and add the project to the Python path:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=${PYTHONPATH}:./
```

## IdealisticSQLBench Dataset

For now, we publish only the development set of IdealisticSQLBench to avoid test set leakage:

`data/datasets/idealisticsqlbench-dev/`