"""Chainlit streaming chat UI for Graph RAG codebase analyzer."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import chainlit as cl

from config.settings import settings
from src.pipeline.query_pipeline import QueryPipeline
from src.storage.chroma_store import ChromaStore

logger = logging.getLogger(__name__)


def _get_available_codebases() -> list[str]:
    """List codebases that have been indexed (have BM25 index files)."""
    index_dir = Path("./data/bm25_index")
    if not index_dir.exists():
        return []
    return [p.stem for p in index_dir.glob("*.pkl")]


@cl.on_chat_start
async def on_chat_start():
    """Initialize session on chat start."""
    codebases = _get_available_codebases()

    if not codebases:
        await cl.Message(
            content=(
                "**No codebases indexed yet.**\n\n"
                "Index a codebase first:\n"
                "```bash\n"
                "python -m src.pipeline.indexing_pipeline --path /path/to/repo\n"
                "```\n"
                "or via the API:\n"
                "```bash\n"
                "curl -X POST http://localhost:8000/index \\\n"
                "  -H 'Content-Type: application/json' \\\n"
                "  -d '{\"codebase_path\": \"/path/to/repo\"}'\n"
                "```"
            )
        ).send()
        cl.user_session.set("codebase_id", None)
        return

    if len(codebases) == 1:
        codebase_id = codebases[0]
        cl.user_session.set("codebase_id", codebase_id)
        await cl.Message(
            content=f"**Graph RAG Codebase Analyzer**\n\nLoaded codebase: `{codebase_id}`\n\nAsk me anything about the code!"
        ).send()
    else:
        # Multiple codebases — let user choose
        actions = [
            cl.Action(name=cb, value=cb, label=cb, description=f"Analyze {cb}")
            for cb in codebases
        ]
        await cl.Message(
            content="**Select a codebase to analyze:**",
            actions=actions,
        ).send()
        cl.user_session.set("codebase_id", codebases[0])


@cl.action_callback(".*")
async def on_action(action: cl.Action):
    """Handle codebase selection."""
    codebase_id = action.value
    cl.user_session.set("codebase_id", codebase_id)
    await cl.Message(content=f"Switched to codebase: `{codebase_id}`\n\nWhat would you like to know?").send()


@cl.on_message
async def on_message(message: cl.Message):
    """Handle incoming user messages with streaming response."""
    question = message.content.strip()
    if not question:
        return

    codebase_id = cl.user_session.get("codebase_id")

    # Show thinking indicator
    msg = cl.Message(content="")
    await msg.send()

    try:
        pipeline = QueryPipeline(codebase_id=codebase_id)

        # Collect sources alongside streaming
        full_answer = ""
        async for token in pipeline.stream(question, codebase_id):
            await msg.stream_token(token)
            full_answer += token

        await msg.update()

        # Append source references as expandable elements
        chroma = ChromaStore()
        # Re-run retrieval to get sources (lightweight — cached embeddings)
        state = await pipeline.run(question, codebase_id)
        sources = state.get("sources", [])

        if sources:
            source_text = "\n".join(f"- `{s}`" for s in sorted(set(sources)))
            source_el = cl.Text(
                name="Sources",
                content=f"**Referenced files:**\n{source_text}",
                display="side",
            )
            await cl.Message(content="", elements=[source_el]).send()

    except Exception as e:
        logger.error("Query failed: %s", e, exc_info=True)
        await cl.Message(
            content=f"**Error:** {e}\n\nCheck that Ollama is running and the codebase is indexed."
        ).send()


@cl.password_auth_callback
def auth_callback(username: str, password: str):
    """Optional password protection. Set CHAINLIT_AUTH_SECRET in .env to enable."""
    import os
    auth_secret = os.getenv("CHAINLIT_AUTH_SECRET")
    if not auth_secret:
        # No auth configured — allow all
        return cl.User(identifier=username)
    if password == auth_secret:
        return cl.User(identifier=username)
    return None
