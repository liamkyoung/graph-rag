#!/usr/bin/env bash
# Pull required Ollama models for Graph RAG
set -euo pipefail

echo "Pulling Ollama models for Graph RAG..."

# Check Ollama is running
if ! ollama list &>/dev/null; then
    echo "ERROR: Ollama is not running. Start it with: ollama serve"
    exit 1
fi

# Embedding model (small, fast)
echo "Pulling nomic-embed-text..."
ollama pull nomic-embed-text

# LLM model (best code comprehension, 128K context)
echo "Pulling qwen2.5-coder:14b (requires ~10GB VRAM)..."
ollama pull qwen2.5-coder:14b

echo ""
echo "Available models:"
ollama list

echo ""
echo "Done! Models ready for Graph RAG."
