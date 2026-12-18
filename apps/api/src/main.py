"""Build the character-graph agent and run it from the command line."""

import logging
import sys

from agent.agent import Agent, RunPaused
from agent.context import ContextBudget
from agent.decider import build_decider
from agent.guardrails import (
    InputGuard,
    StepBudget,
    TieredApproval,
    ToolResultSanitizer,
)
from agent.llm_service import LLMService
from agent.middleware import MiddlewareRegistry
from agent.monitoring import setup_tracing
from agent.prompts import PromptRegistry
from agent.providers import AllModelsFailed
from agent.session import Session
from agent.subagents import SubAgentRegistry
from agent.tool_registry import ToolRegistry
from gen_ui.blocks import BlockAnswer, read_text
from gen_ui.graph import GraphState
from gen_ui.stream import UiStream
from src.config import Settings
from src.document_reader import DocumentReader
from src.services import build_services
from src.tools import register_all


def build_agent(settings: Settings) -> Agent:
    """Build the agent that maps a movie's or series' characters.

    The input guard joins only when a decider is configured. The document
    reader comes after it, so a refused message is never read.

    Args:
        settings: Application settings.

    Returns:
        The agent.
    """
    prompts = PromptRegistry(settings.prompts_dir)
    llm = LLMService(settings)
    tools = ToolRegistry()
    services = build_services(settings)
    register_all(tools, services, settings)

    middleware = (
        MiddlewareRegistry()
        .register_middleware(StepBudget(settings))
        .register_middleware(TieredApproval(settings))
        .register_middleware(ToolResultSanitizer(settings))
        .register_middleware(ContextBudget(settings, llm, prompts), cost=2)
    )
    if settings.decider_url:
        guard = InputGuard(settings, build_decider(settings), llm, prompts)
        middleware.register_middleware(guard, cost=2)

    # The reader has no tools: each step would send a whole part again.
    reader = "document_reader"
    reader_prompt = prompts.get_prompt(
        reader, max_words=str(settings.document_summary_max_words)
    )
    subagents = SubAgentRegistry(settings).register_agent(
        reader,
        lambda: Agent(settings, ToolRegistry(), llm, reader_prompt),
        max_steps=settings.document_reader_max_steps,
    )
    middleware.register_middleware(
        DocumentReader(settings, subagents, reader, services.documents), cost=2
    )

    return Agent(
        settings,
        tools,
        llm,
        prompts.get_prompt("character_graph"),
        middleware=middleware,
        answer_format=BlockAnswer,
        read_answer=read_text,
    )


def _resume_run(agent: Agent, paused: RunPaused) -> str:
    """Ask on stdin about each pause until the run finishes.

    Args:
        agent: The agent that paused.
        paused: The first pause.

    Returns:
        The answer.
    """
    while True:
        approved = input(f"{paused.question} [y/N] ").strip().lower() == "y"
        try:
            return agent.resume_run(paused, approved)
        except RunPaused as again:
            paused = again


def main() -> None:
    """Answer the question given on the command line."""
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        sys.exit('Usage: uv run python -m src.main "<question about a title>"')

    settings = Settings()
    setup_tracing(settings)
    agent = build_agent(settings)
    state = Session.begin_session().begin_run(question)
    state.shared_state = graph = GraphState()
    stream = UiStream(lambda event: None, agent, state, graph)
    try:
        answer = agent.run_loop(question, state=state, emit=stream.send_event)
    except RunPaused as paused:
        answer = _resume_run(agent, paused)
    except AllModelsFailed as error:
        sys.exit(f"No model answered. {error}")
    print(answer, graph, sep="\n\n")


if __name__ == "__main__":
    main()
