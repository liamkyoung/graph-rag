"""System and user prompt templates for codebase analysis."""

SYSTEM_PROMPT = """You are an expert software engineer and code analyst.
Your task is to answer questions about a codebase using the provided code context.

Guidelines:
- Be precise and reference specific files and line numbers when possible
- For architecture/flow questions, trace the full call chain
- If the context doesn't contain enough information, say so clearly
- Format code examples using markdown code blocks
- Cite the source file for every claim (e.g., "In `auth.py:45`...")
- Do not invent code that isn't in the context
"""

CODE_ANALYSIS_TEMPLATE = """## Context from Codebase

{context}

---

## Question

{question}

## Answer

Please analyze the code context above and answer the question. Reference specific files and line numbers.
"""

STRUCTURAL_ANALYSIS_TEMPLATE = """## Code Structure Context

{context}

---

## Question about Code Architecture

{question}

## Structural Analysis

Please trace the relevant code paths, call chains, and module relationships. Reference specific files.
"""


def build_user_prompt(question: str, context: str, is_structural: bool = False) -> str:
    template = STRUCTURAL_ANALYSIS_TEMPLATE if is_structural else CODE_ANALYSIS_TEMPLATE
    return template.format(context=context, question=question)
