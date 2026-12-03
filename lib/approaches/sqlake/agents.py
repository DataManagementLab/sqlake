import abc
import attrs
import logging
import pydantic
import time
import typing
from pydantic import ValidationError

from lib import llms
from lib.approaches.sqlake.actions import BaseAction
from lib.approaches.sqlake.state import HistoryEntry, State
from lib.config import RunConfig

logger = logging.getLogger(__name__)


@attrs.define
class BaseAgent(abc.ABC):
    config: RunConfig
    response_model: type[pydantic.BaseModel]
    messages: list[dict] = attrs.field(factory=list)

    @abc.abstractmethod
    def call(self, state: State, trace: dict) -> None:
        raise NotImplementedError()

    def make_request(self, tools: list[dict] | None, trace: dict) -> dict:
        schema = self.response_model.model_json_schema()
        schema["additionalProperties"] = False

        response_format = {
            "type": "json_schema",
            "name": f"sqlake_{self.response_model.__name__}",
            "strict": True,
            "schema": schema,
        }

        request = {
            "model": self.config.llm_model,
            "reasoning": {"effort": self.config.llm_reasoning_effort, "summary": "auto"},
            "text": {"format": response_format},
            "input": self.messages,
        }

        if tools is not None:
            request["tools"] = tools

        response = llms.execute(request, budget=None)
        trace.setdefault("responses", []).append(response)
        assert "output" in response, f"LLM request failed: {response}"
        self.messages += response["output"]
        logger.info(f"{self.__class__.__name__}: context is now {response['usage']['total_tokens']} tokens")
        return response


ledger_add_entries_definition = {
    "type": "function",
    "name": "add_ledger_entries",
    "description": "Add new tasks to the task ledger (e.g. searching for specific tables, constructing a specific view, checking the completeness of a list of specific list of tables)",
    "parameters": {
        "type": "object",
        "properties": {
            "new_tasks": {
                "type": "array",
                "description": "The new tasks to add to the task ledger",
                "items": {
                    "type": "object",
                    "properties": {
                        "prefix": {
                            "type": "string",
                            "description": "The prefix of the existing task ledger entry to which this task should be added, formatted as 1.2.3. (use empty string to add a new base entry to the ledger)",
                        },
                        "description": {
                            "type": "string",
                            "description": "The short description (half-sentence) of the new task that should be added to the ledger",
                        },
                    },
                    "required": ["prefix", "description"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["new_tasks"],
        "additionalProperties": False,
    },
}


class AddLedgerEntryResponse(pydantic.BaseModel):
    prefix: str
    description: str


class AddLedgerEntriesResponse(pydantic.BaseModel):
    new_tasks: list[AddLedgerEntryResponse]


ledger_mark_entries_as_completed_definition = {
    "type": "function",
    "name": "mark_ledger_entries_as_completed",
    "description": "Mark tasks in the task ledger as completed (e.g. you have found the required tables, you have constructed a view, or the task is no longer required)",
    "parameters": {
        "type": "object",
        "properties": {
            "completed_tasks": {
                "type": "array",
                "description": "The tasks in the task ledger to mark as completed",
                "items": {
                    "type": "object",
                    "properties": {
                        "prefix": {
                            "type": "string",
                            "description": "The prefix of the existing task ledger entry that should be marked as completed (this will also mark all its sub-entries as completed)",
                        },
                    },
                    "required": ["prefix"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["completed_tasks"],
        "additionalProperties": False,
    },
}


class MarkLedgerEntryAsCompletedResponse(pydantic.BaseModel):
    prefix: str


class MarkLedgerEntriesAsCompleted(pydantic.BaseModel):
    completed_tasks: list[MarkLedgerEntryAsCompletedResponse]


class ConstructorAgentResponse(pydantic.BaseModel):
    rewritten_sql_query: str
    rationale: str


@attrs.define
class ConstructorAgent(BaseAgent):
    response_model: type[pydantic.BaseModel] = ConstructorAgentResponse

    def __attrs_post_init__(self) -> None:
        self.messages.append(
            {
                "role": "system",
                "content": """
You are a SQL and data integration expert working with disorganized data lakes. You always return a JSON object when asked.
""".strip(),
            }
        )

        if self.config.sqlake_constructor_use_ledger:
            ledger_explanation = """
Really try to break down the task and decompose the query rewriting into multiple steps. To structure your process, you must the tasks ledger, which allows you to track the required tasks, the (sub-)views that you need, etc. Add tasks to the ledger first, and break down tasks into individual sub-tasks.
""".strip()
            ledger_explanation = f"\n{ledger_explanation}\n"
        else:
            ledger_explanation = ""

        self.messages.append(
            {
                "role": "user",
                "content": f"""
You are part of a multi-agent system which semantically rewrites user-written SQL queries to execute them over data lakes. The user assumes an idealized database schema for their query, so the system has to explore the data lake and adapt the query to the tables that actually exist in the data lake.

At the core of the system is a feedback loop of two agents: the Rewriter agent and the Checker agent. You are the **Rewriter agent**, and your job is to explore the data lake and adapt the user-written SQL query to the actual data lake tables WHILE STILL CLOSELY CAPTURING THE USER'S INTENT.

To explore the data lake, you can use the provided tools.

After you have rewritten the query, the system tries to execute the rewritten query on the data lake tables and forwards the result to the Checker agent, who will evaluate your rewritten query and its execution result and provide helpful feedback for the following iterations.

Your task is to produce a rewritten SQL query (DuckDB dialect) which captures the intent captured by the user-written query and applies it to the data lake tables. Never give up in doing this, and NEVER RETURN AN EMPTY REWRITTEN QUERY!

Your strategy is to build the rewritten query step by step as a cascade of CTEs. Think about which tables you need to construct from the data lake tables to execute the user query, then create these tables as CTEs. Keep in mind that the data lake is messy since it is only a loose collection of tables. For example, a table that is required to execute the user-written query may actually be a JOIN or UNION of multiple data lake tables.
{ledger_explanation}
Your final answer should have the following JSON schema:

{{
  "rewritten_sql_query": "<the rewritten sql query>",
  "rationale": "<a short explanation of the query>"
}}
""".strip(),
            }
        )

    @typing.override
    def call(self, state: State, trace: dict) -> None:
        logger.info("calling constructor")
        before = time.time()

        if len(state.history.entries) == 0:
            self.messages.append(
                {
                    "role": "user",
                    "content": f"""
## The User-Written SQL Query

```sql
{state.query}
```

""".strip(),
                }
            )
        else:
            self.messages.append(
                {
                    "role": "user",
                    "content": f"""
The last rewritten query you proposed has the following execution result:

{state.history.last_entry.execution_result_preview_block}

The Checker agent gave the following feedback:

{state.history.last_entry.feedback}
""".strip(),
                }
            )

        tools = [
            action.definition()
            for action in BaseAction.registry.values()
            if action.name not in self.config.sqlake_disabled_actions
        ]
        if self.config.sqlake_constructor_use_ledger:
            tools += [ledger_add_entries_definition, ledger_mark_entries_as_completed_definition]

        for action_iteration_ix in range(self.config.sqlake_constructor_max_action_iterations):
            logging.info(
                f"constructor action iteration {action_iteration_ix + 1}/{self.config.sqlake_constructor_max_action_iterations} in feedback loop iteration {state.iteration + 1}/{self.config.sqlake_max_feedback_iterations}"
            )

            if action_iteration_ix == self.config.sqlake_constructor_max_action_iterations - 1:
                logging.info("last constructor action iteration, no tool calls allowed")
                tools = []

            response = self.make_request(tools, trace)

            # handle action calls
            actions = []
            did_tool_calls = False
            for item in response["output"]:
                if item["type"] == "function_call":
                    did_tool_calls = True
                    if self.config.sqlake_constructor_use_ledger:
                        if item["name"] == "add_ledger_entries":
                            logger.info("constructor adding ledger entries")
                            args = AddLedgerEntriesResponse.model_validate_json(item["arguments"])
                            prefixes_and_descriptions = [(e.prefix, e.description) for e in args.new_tasks]
                            ledger_response_content = state.ledger.add_entries(prefixes_and_descriptions)
                            # logger.info(f"constructor ledger update:\n{ledger_response_content}")
                            self.messages.append(
                                {
                                    "type": "function_call_output",
                                    "call_id": item["call_id"],
                                    "output": ledger_response_content,
                                }
                            )
                            continue
                        elif item["name"] == "mark_ledger_entries_as_completed":
                            logger.info("constructor marking ledger entries as completed")
                            args = MarkLedgerEntriesAsCompleted.model_validate_json(item["arguments"])
                            prefixes = [e.prefix for e in args.completed_tasks]
                            ledger_response_content = state.ledger.mark_entries_as_completed(prefixes)
                            # logger.info(f"constructor ledger update:\n{ledger_response_content}")
                            self.messages.append(
                                {
                                    "type": "function_call_output",
                                    "call_id": item["call_id"],
                                    "output": ledger_response_content,
                                }
                            )
                            continue

                    action_class = BaseAction.registry[item["name"]]
                    trace["action_calls"].append({"iteration": state.iteration, "action": action_class.name})
                    action_args = action_class.args_model.model_validate_json(item["arguments"])
                    action = action_class(self.config, **action_args.model_dump())
                    actions.append(action)
                    logging.info(f"constructor executing action {action.signature}")
                    before = time.time()
                    action_response_content = action.execute("constructor", state, trace)
                    after = time.time()
                    logger.info(f"constructor executed action {action.name} in {after - before:.2f}s")
                    self.messages.append(
                        {
                            "type": "function_call_output",
                            "call_id": item["call_id"],
                            "output": action_response_content,
                        }
                    )

            if not did_tool_calls:
                break

        content = response["output"][-1]["content"][-1]["text"]

        try:
            response = ConstructorAgentResponse.model_validate_json(content)
        except ValidationError:
            logger.error(f"failed to parse constructor response:\n{content}")
            trace["validation_errors"] = "failed_to_validate_constructor_response"
            raise

        state.history.entries.append(
            HistoryEntry(self.config, state.iteration, actions, response.rewritten_sql_query, response.rationale)
        )

        after = time.time()
        logger.info(f"called constructor in {after - before:.2f}s")


class ReviewerAgentResponse(pydantic.BaseModel):
    terminate: bool
    feedback: str


@attrs.define
class ReviewerAgent(BaseAgent):
    response_model: type[pydantic.BaseModel] = ReviewerAgentResponse

    def __attrs_post_init__(self) -> None:
        self.messages.append(
            {
                "role": "system",
                "content": """
You are a SQL and data integration expert working with disorganized data lakes. You always return a JSON object when asked.
""".strip(),
            }
        )

        self.messages.append(
            {
                "role": "user",
                "content": f"""
You are part of a multi-agent system which semantically rewrites user-written SQL queries to execute them over data lakes. The user assumes an idealized database schema for their query, so the system has to explore the data lake and adapt the query to the tables that actually exist in the data lake.

At the core of the system is a feedback loop of two agents: the Rewriter agent and the Checker agent. The Rewriter agent rewrites the user-written SQL query to adapt it to the data lake tables. You are the **Checker agent**, and your job is to double-check the adapted SQL query and its execution result to check if they correctly transfer the user's intent to the data lake tables, and to provide helpful feedback to the Rewriter if they do not.

Your task is to evaluate the rewritten SQL query from this iteration to decide if it matches the user's intent and computes the desired result from the data lake. Summarize your reasoning in a couple of sentences and provide helpful feedback to the Rewriter.

Here are some things to look out for:

- Make sure that the output table's schema exactly matches the user-written SQL query.
- Think carefully about which data lake tables are required to answer the user-written query. One table referred to in the user-written query is often a UNION or JOIN of multiple data lake tables. Has the Rewriter spent sufficient effort to find all potentially required data lake tables? Does the rewritten query capture all of these tables? This is a hard task, and there are no simple shortcuts to decide which tables are required.
- Think carefully about duplicates when computing unions of tables. How can you identify the entities referred to in the user-written query?
- Pay special attention if the result table of the rewritten query is empty or contains only few rows. Is this reasonable? Motivate the Rewriter agent to further explore the data lake.

Your final answer should have the following JSON schema:

{{
  "terminate": <true or false, whether to terminate and return the last rewritten version of the query to the user>,
  "feedback": "some sentences about your reasoning and feedback to the rewriter"
}}
""".strip(),
            }
        )

    @typing.override
    def call(self, state: State, trace: dict) -> None:
        logger.info("calling reviewer")
        before = time.time()

        if len(state.history.entries) == 1:
            self.messages.append(
                {
                    "role": "user",
                    "content": f"""
## The User-Written SQL Query

```sql
{state.query}
```
""".strip(),
                }
            )

        self.messages.append(
            {
                "role": "user",
                "content": f"""
Additional context since the last iteration:

{state.scratchpad.artifact_delta_block_for("reviewer")}

The last proposed rewritten query:

```sql
{state.history.last_entry.rewritten_query}
```

Rationale: {state.history.last_entry.rationale}

Its execution result:

{state.history.last_entry.execution_result_preview_block}
""".strip(),
            }
        )

        response = self.make_request(None, trace)

        content = response["output"][-1]["content"][-1]["text"]
        try:
            response = ReviewerAgentResponse.model_validate_json(content)
        except ValidationError:
            logger.error(f"failed to parse reviewer response:\n{content}")
            trace["validation_errors"] = "failed_to_validate_reviewer_response"
            raise

        state.history.last_entry.feedback = response.feedback
        state.history.last_entry.terminate = response.terminate

        after = time.time()
        logger.info(f"called reviewer in {after - before:.2f}s")
