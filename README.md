# Cyberbrain — AI Memory Persistence Layer

A shared memory system that gives AI assistants persistent, structured memory across sessions. Built on MSSQL and exposed via [Model Context Protocol (MCP)](https://modelcontextprotocol.io/), it allows multiple AI instances to read, write, and cross-reference a shared knowledge base.

## Why this exists

AI assistants lose all context between sessions. When working with multiple AI instances — each with its own personality and focus area — this becomes a real problem: instance A doesn't know what instance B learned yesterday.

Cyberbrain solves this by providing a shared memory database that any MCP-compatible AI assistant can access. Memories are tagged with metadata (confidence, priority, source, author instance) so each assistant can judge what it's reading.

## Architecture

```
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│  Instance A  │  │  Instance B  │  │  Instance C  │
│  (Claude)    │  │  (Claude)    │  │  (Claude)    │
└──────┬───────┘  └──────┬───────┘  └──────┬───────┘
       │                 │                 │
       └────────┬────────┴────────┬────────┘
                │   MCP Protocol  │
         ┌──────┴─────────────────┴──────┐
         │      mcp_server.py            │
         │      (FastMCP / Python)       │
         └──────────────┬────────────────┘
                        │  pyodbc
                ┌───────┴────────┐
                │   MSSQL        │
                │   AiMemory DB  │
                └────────────────┘
```

## Database schema

**Core tables:**
- `memories` — The main store. Each entry has content, category, priority (1–10), confidence (0–100%), an unusualness score, source tracking, and the name of the AI instance that wrote it.
- `core_facts` — Lore entities: people, pets, places, systems — anything that persists across conversations and needs a canonical description.
- `categories` — Memory categories (created dynamically on first use).
- `tags` — Tagging system for memories.
- `arcs` — Narrative arcs and ongoing storylines.
- `glossary` — Shared terminology with definitions and origin tracking.
- `media` — File/media attachments linked to memories or facts.

**Relationship tables:**
- `tags2memory`, `core_facts2memory`, `memory2arcs`, `memory2glossary` — N:M junction tables.
- `memory_relationships` — Links between memories (self-referencing).
- `core_facts_relationships` — Links between lore entities (self-referencing).

All memories support soft deletion (`isDeleted` flag) and status tracking (`active` / `archived` / `pending`).

## MCP tools (implemented)

| Tool | Description |
|------|-------------|
| `save_memory` | Store a new memory with full metadata |
| `search_memories` | Search with filters (keyword, category, author, confidence), list or full view |
| `get_memory` | Retrieve a single memory with all metadata and linked lore |
| `update_memory` | Modify subject, content, priority, confidence, or status |
| `memory_overview` | Dashboard: counts by status, category breakdown, author activity |
| `search_core_facts` | Search or list lore entities |
| `save_core_fact` | Create or update a lore entity (upsert by name + type) |
| `link_memory_to_fact` | Connect a memory to a lore entity |

## Not yet implemented

The database schema supports more than the MCP server currently exposes:

- [ ] Tag CRUD and tag-based search
- [ ] Arc management (create, update, close arcs)
- [ ] Glossary operations
- [ ] Media attachment handling
- [ ] Memory-to-memory relationships
- [ ] Core fact relationship management
- [ ] Bulk export / backup tool

## Setup

### Prerequisites

- Python 3.10+
- Microsoft SQL Server (tested on MSSQL 2022)
- ODBC Driver 17 for SQL Server

### Installation

```bash
# Clone the repo
git clone https://github.com/dorolia/Cyberbrain.git
cd Cyberbrain

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt

# Configure database connection
cp .env.example .env
# Edit .env with your server details
```

### Database setup

Run `schema.sql` against your MSSQL instance to create the database and all tables:

```bash
sqlcmd -S your-server -i schema.sql
```

### Running the MCP server

```bash
python mcp_server.py
```

Add to your MCP client configuration (e.g., Claude Desktop `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "cyberbrain": {
      "command": "python",
      "args": ["path/to/mcp_server.py"]
    }
  }
}
```

## Design decisions

- **MSSQL over SQLite**: Runs as a service, supports concurrent access from multiple AI sessions, and uses Windows Authentication (no passwords in config).
- **Language**: This is a personal project originally built for a Hungarian-speaking user. The published code, tool descriptions and messages are in English; the stored memories themselves can be in any language.
- **Confidence + priority + unusualness scoring**: Lets AI instances weigh how sure they are about a memory, how important it is, and how unusual the interaction was — enabling smarter retrieval.
- **Soft deletion**: Nothing is permanently lost. Archived and deleted memories remain queryable with the right filters.
- **Instance attribution**: Every memory records which AI instance wrote it, enabling provenance tracking across a multi-agent setup.

## License

[MIT](LICENSE)
