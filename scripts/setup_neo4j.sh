#!/usr/bin/env bash
# Wait for Neo4j to be healthy and apply schema constraints
set -euo pipefail

NEO4J_URI="${NEO4J_URI:-bolt://localhost:7687}"
NEO4J_USER="${NEO4J_USER:-neo4j}"
NEO4J_PASSWORD="${NEO4J_PASSWORD:-graphrag_password}"
MAX_WAIT=120
WAIT_INTERVAL=5

echo "Waiting for Neo4j at $NEO4J_URI..."

elapsed=0
while ! cypher-shell -a "$NEO4J_URI" -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" "RETURN 1" &>/dev/null; do
    if [ $elapsed -ge $MAX_WAIT ]; then
        echo "ERROR: Neo4j did not become available within ${MAX_WAIT}s"
        exit 1
    fi
    echo "  Waiting... (${elapsed}s elapsed)"
    sleep $WAIT_INTERVAL
    elapsed=$((elapsed + WAIT_INTERVAL))
done

echo "Neo4j is ready! Applying schema..."

python -c "
import asyncio
from src.graph.neo4j_client import Neo4jClient
from src.graph.schema import apply_schema

async def main():
    client = Neo4jClient()
    await client.verify_connectivity()
    await apply_schema(client)
    await client.close()
    print('Schema applied successfully!')

asyncio.run(main())
"

echo "Neo4j setup complete."
