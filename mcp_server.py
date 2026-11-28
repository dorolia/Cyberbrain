import os
import pyodbc
from typing import Literal
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

# Initialize the MCP server
mcp = FastMCP("CyberBrain")

# Database connection helper
def get_db_connection():
    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_DATABASE")
    driver = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")
    conn_str = (
        f"Driver={{{driver}}};"
        f"Server={server};"
        f"Database={database};"
        f"Trusted_Connection=yes;"
    )
    return pyodbc.connect(conn_str)

# --- Save a memory ---
@mcp.tool()
def save_memory(
    category_name: str,
    subject: str,
    content: str,
    priority: int,
    confidence: int,
    source: Literal["user", "system", "api_extension"],
    instance_name: str,
    unusualness_score: int,
    user_apparent_state: str,
    interaction_archetype: Literal["chat", "command", "observation"]
) -> str:
    """
    Save a new memory or piece of information to the database.
    Existing categories are shown by memory_overview; passing a new name creates the category.
    The returned Memory ID can then be used for linking (link_memory_to_fact).

    Fields with restricted values (enforced by CHECK constraints in the database):
    - source: 'user' | 'system' | 'api_extension'
    - interaction_archetype: 'chat' | 'command' | 'observation'
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # 1. Create the category if it does not exist yet (categories are created on demand)
        cursor.execute(
            "IF NOT EXISTS (SELECT 1 FROM categories WHERE name = ?) INSERT INTO categories (name) VALUES (?);",
            category_name, category_name
        )
        conn.commit()

        # Look up the category ID
        cursor.execute("SELECT id FROM categories WHERE name = ?;", category_name)
        category_id = cursor.fetchone()[0]

        # 2. Insert the memory itself
        insert_query = """
            INSERT INTO memories (category_id, subject, content, priority, confidence, source, created_by_instance,
            unusualness_score, user_apparent_state, interaction_archetype, status)
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active');
        """
        cursor.execute(
            insert_query,
            category_id, subject, content, priority, confidence, source, instance_name, unusualness_score, user_apparent_state, interaction_archetype
        )
        memory_id = int(cursor.fetchone()[0])
        conn.commit()

        cursor.close()
        conn.close()

        return f"Success! Memory saved with subject '{subject}' (Memory ID: {memory_id}, Category ID: {category_id})."

    except Exception as e:
        return f"An error occurred while saving: {str(e)}"

# --- Output formatting helpers ---
VALID_STATUSES = ("active", "archived", "pending")


def _one_line(text, max_len: int = 160) -> str:
    """Single-line excerpt of a multi-line text, for the list view."""
    if not text:
        return ""
    flat = " ".join(str(text).split())
    return flat if len(flat) <= max_len else flat[: max_len - 1].rstrip() + "…"


def _fmt_dt(value) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if value else "?"


# --- Search memories ---
@mcp.tool()
def search_memories(
    query: str = None,
    category_name: str = None,
    min_confidence: int = 0,
    status: str = "active",
    instance_name: str = None,
    limit: int = 20,
    full: bool = False,
) -> str:
    """
    Search memories. By default returns a LIST VIEW (ID, date, author, category, subject,
    short excerpt) — the full text of a memory is returned by get_memory(memory_id).

    Filters: keyword (query: in the subject or the content), category (category_name),
    author (instance_name, e.g. 'Nox'), minimum confidence (min_confidence),
    status (status: 'active' | 'archived' | 'pending' | 'all').
    limit: at most this many results (default 20, max 100), newest first.
    full=True: also returns the full text for every result (use only for narrow searches).
    """
    try:
        limit = max(1, min(int(limit), 100))
        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            where = " WHERE ISNULL(m.confidence, 0) >= ? AND ISNULL(m.isDeleted, 0) = 0"
            params = [min_confidence]

            if status and status.lower() != "all":
                where += " AND m.status = ?"
                params.append(status)

            # Keyword search (in subject or content)
            if query:
                where += " AND (m.subject LIKE ? OR m.content LIKE ?)"
                params.append(f"%{query}%")
                params.append(f"%{query}%")

            if category_name:
                where += " AND c.name = ?"
                params.append(category_name)

            if instance_name:
                where += " AND m.created_by_instance = ?"
                params.append(instance_name)

            from_sql = " FROM memories m LEFT JOIN categories c ON m.category_id = c.id"

            cursor.execute("SELECT COUNT(*)" + from_sql + where + ";", params)
            total = int(cursor.fetchone()[0])

            content_col = "m.content" if full else "LEFT(m.content, 400)"
            sql = (
                "SELECT TOP (?) m.id, c.name AS category, m.subject, "
                + content_col + " AS content, m.priority, m.confidence, m.source, m.status, "
                "m.created_at, m.created_by_instance AS instance"
                + from_sql + where
                + " ORDER BY m.created_at DESC, m.id DESC;"
            )
            cursor.execute(sql, [limit] + params)
            rows = cursor.fetchall()
            cursor.close()
        finally:
            conn.close()

        if not rows:
            return "No memories in the database match the search criteria."

        mode = "with full text" if full else "list view — full text: get_memory(memory_id)"
        result_text = f"--- RESULTS: {len(rows)} / {total} ({mode}) ---\n\n"
        for row in rows:
            category = (row.category or "?").upper()
            result_text += (
                f"📌 #{row.id} | {_fmt_dt(row.created_at)} | {row.instance or '?'} | [{category}] "
                f"| P{row.priority} C{row.confidence}%"
            )
            if row.status != "active":
                result_text += f" | {row.status}"
            result_text += f"\n   {row.subject}\n"
            if full:
                result_text += f"   Content: {row.content}\n"
                result_text += "-" * 40 + "\n"
            else:
                result_text += f"   › {_one_line(row.content)}\n"

        if total > len(rows):
            result_text += f"\n({total - len(rows)} more results: narrow the search or raise the limit.)\n"
        return result_text

    except Exception as e:
        return f"An error occurred while searching: {str(e)}"


# --- Full text and all metadata of a single memory ---
@mcp.tool()
def get_memory(memory_id: int) -> str:
    """
    Full content of a single memory, with all metadata and its linked lore entities.
    Take the ID from the search_memories list.
    """
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT m.id, c.name AS category, m.subject, m.content, m.priority, m.confidence,
                       m.unusualness_score, m.source, m.status, m.user_apparent_state,
                       m.interaction_archetype, m.created_at, m.created_by_instance AS instance,
                       m.last_updated_at
                FROM memories m
                LEFT JOIN categories c ON m.category_id = c.id
                WHERE m.id = ? AND ISNULL(m.isDeleted, 0) = 0;
                """,
                memory_id,
            )
            row = cursor.fetchone()
            if not row:
                return f"No memory with ID {memory_id}."

            cursor.execute(
                """
                SELECT f.id, f.name, f.type
                FROM core_facts2memory l
                JOIN core_facts f ON f.id = l.core_facts_id
                WHERE l.memory_id = ?
                ORDER BY f.name;
                """,
                memory_id,
            )
            facts = cursor.fetchall()
            cursor.close()
        finally:
            conn.close()

        out = f"📌 #{row.id} [{(row.category or '?').upper()}] {row.subject}\n"
        out += f"Author: {row.instance or '?'} | Created: {_fmt_dt(row.created_at)}"
        if row.last_updated_at:
            out += f" | Modified: {_fmt_dt(row.last_updated_at)}"
        out += f" | Status: {row.status}\n"
        out += (
            f"Priority: {row.priority}/10 | Confidence: {row.confidence}% | "
            f"Unusualness: {row.unusualness_score} | Source: {row.source} | "
            f"Archetype: {row.interaction_archetype} | User state: {row.user_apparent_state}\n"
        )
        if facts:
            out += "Linked lore: " + ", ".join(f"{f.name} ({f.type}, ID: {f.id})" for f in facts) + "\n"
        out += "\n" + (row.content or "")
        return out

    except Exception as e:
        return f"An error occurred while retrieving the memory: {str(e)}"


# --- Edit / archive a memory ---
@mcp.tool()
def update_memory(
    memory_id: int,
    subject: str = None,
    content: str = None,
    priority: int = None,
    confidence: int = None,
    status: str = None,
) -> str:
    """
    Modify an existing memory: only the given fields change.
    status: 'active' | 'archived' | 'pending' — an archived memory is not deleted,
    it is only left out of the default search (findable with status='archived' or 'all').

    Convention: correct your own entries. Do not rewrite another instance's text —
    if it is outdated or wrong, write a new memory about it and at most archive the old one.
    """
    try:
        sets, params = [], []
        if subject is not None:
            sets.append("subject = ?"); params.append(subject)
        if content is not None:
            sets.append("content = ?"); params.append(content)
        if priority is not None:
            sets.append("priority = ?"); params.append(priority)
        if confidence is not None:
            sets.append("confidence = ?"); params.append(confidence)
        if status is not None:
            if status not in VALID_STATUSES:
                return f"Invalid status: '{status}'. Allowed: {', '.join(VALID_STATUSES)}."
            sets.append("status = ?"); params.append(status)
        if not sets:
            return "Nothing to update: provide at least one field."

        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE memories SET " + ", ".join(sets)
                + ", last_updated_at = GETDATE() WHERE id = ? AND ISNULL(isDeleted, 0) = 0;",
                params + [memory_id],
            )
            changed = cursor.rowcount
            conn.commit()
            cursor.close()
        finally:
            conn.close()

        if not changed:
            return f"No memory with ID {memory_id}; nothing was changed."
        fields = ", ".join(x.split(" = ")[0] for x in sets)
        return f"Success! Memory {memory_id} updated ({fields})."

    except Exception as e:
        return f"An error occurred while updating: {str(e)}"


# --- Overview: what is in the database ---
@mcp.tool()
def memory_overview() -> str:
    """
    Quick overview: how many memories there are, which categories exist, who wrote
    to the database and when last. A good first call at the start of a new conversation.
    """
    try:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            live = "ISNULL(m.isDeleted, 0) = 0"

            cursor.execute(f"SELECT m.status, COUNT(*) AS n FROM memories m WHERE {live} GROUP BY m.status;")
            statuses = cursor.fetchall()

            cursor.execute(
                f"""
                SELECT c.name, COUNT(m.id) AS n
                FROM categories c
                LEFT JOIN memories m ON m.category_id = c.id AND {live}
                GROUP BY c.name
                ORDER BY n DESC, c.name;
                """
            )
            categories = cursor.fetchall()

            cursor.execute(
                f"""
                SELECT m.created_by_instance AS instance, COUNT(*) AS n, MAX(m.created_at) AS last_at
                FROM memories m
                WHERE {live}
                GROUP BY m.created_by_instance
                ORDER BY last_at DESC;
                """
            )
            instances = cursor.fetchall()

            cursor.execute("SELECT COUNT(*) FROM core_facts;")
            fact_count = int(cursor.fetchone()[0])
            cursor.close()
        finally:
            conn.close()

        total = sum(r.n for r in statuses)
        out = f"--- CYBERBRAIN OVERVIEW ---\nMemories: {total}"
        if statuses:
            out += " (" + ", ".join(f"{r.status or '?'}: {r.n}" for r in statuses) + ")"
        out += f"\nLore entities (core facts): {fact_count}\n"
        out += "\nCategories:\n" + "".join(f"  {r.name}: {r.n}\n" for r in categories)
        out += "\nAuthors:\n" + "".join(
            f"  {r.instance or '?'}: {r.n} memories, last at {_fmt_dt(r.last_at)}\n" for r in instances
        )
        return out

    except Exception as e:
        return f"An error occurred while building the overview: {str(e)}"


# --- Search / list lore entities ---
@mcp.tool()
def search_core_facts(query: str = None, fact_type: str = None, limit: int = 50) -> str:
    """
    List or search core fact (lore) entities — this is where you get the IDs
    for link_memory_to_fact. Filters: keyword in the name or description (query),
    type (fact_type, e.g. 'person'). Without filters lists all of them (limit: default 50, max 200).
    """
    try:
        limit = max(1, min(int(limit), 200))
        where, params = " WHERE 1 = 1", []
        if query:
            where += " AND (f.name LIKE ? OR f.description LIKE ?)"
            params += [f"%{query}%", f"%{query}%"]
        if fact_type:
            where += " AND f.type = ?"
            params.append(fact_type)

        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT TOP (?) f.id, f.name, f.type, f.description, f.valid_until, f.last_updated_at, "
                "(SELECT COUNT(*) FROM core_facts2memory l WHERE l.core_facts_id = f.id) AS memory_count "
                "FROM core_facts f" + where + " ORDER BY f.name;",
                [limit] + params,
            )
            rows = cursor.fetchall()
            cursor.close()
        finally:
            conn.close()

        if not rows:
            return "No lore entities match the criteria."

        out = f"--- LORE ENTITIES ({len(rows)}) ---\n\n"
        for r in rows:
            out += f"🔹 #{r.id} {r.name} ({r.type or '?'}) — {r.memory_count} linked memories"
            if r.valid_until:
                out += f" | valid until: {_fmt_dt(r.valid_until)}"
            out += f"\n   {r.description or ''}\n"
        return out

    except Exception as e:
        return f"An error occurred while searching lore: {str(e)}"


# --- Save a core fact (lore entity) ---
@mcp.tool()
def save_core_fact(
    name: str,
    fact_type: str,
    description: str,
    valid_until: str = None
) -> str:
    """
    Create or update a core fact (lore entity).
    fact_type can be: person, dog, location, system, etc.
    valid_until format: 'YYYY-MM-DD HH:MM:SS' (if it expires).
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Check whether an entity with this name and type already exists
        cursor.execute("SELECT id FROM core_facts WHERE name = ? AND type = ?;", name, fact_type)
        row = cursor.fetchone()

        if row:
            # If it exists, update the description and the timestamp
            fact_id = row[0]
            update_query = """
                UPDATE core_facts
                SET description = ?, last_updated_at = GETDATE(), valid_until = ?
                WHERE id = ?;
            """
            cursor.execute(update_query, description, valid_until, fact_id)
            conn.commit()
            msg = f"Success! Lore '{name}' ({fact_type}) updated (ID: {fact_id})."
        else:
            # If it is new, insert it. OUTPUT INSERTED.id returns the new row's ID
            # in the same statement — no separate query, no scope issues.
            insert_query = """
                INSERT INTO core_facts (name, type, description, valid_until)
                OUTPUT INSERTED.id
                VALUES (?, ?, ?, ?);
            """
            cursor.execute(insert_query, name, fact_type, description, valid_until)
            fact_id = int(cursor.fetchone()[0])
            conn.commit()
            msg = f"Success! New lore entity created: '{name}' ({fact_type}) (ID: {fact_id})."

        cursor.close()
        conn.close()
        return msg

    except Exception as e:
        return f"An error occurred while saving the core fact: {str(e)}"


# --- Link a memory to a core fact ---
@mcp.tool()
def link_memory_to_fact(memory_id: int, core_facts_id: int) -> str:
    """
    Link an existing memory to a core fact (lore) entity.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Insert into the junction table unless the link already exists
        check_sql = "SELECT 1 FROM core_facts2memory WHERE memory_id = ? AND core_facts_id = ?;"
        cursor.execute(check_sql, memory_id, core_facts_id)

        if cursor.fetchone():
            return "This link already exists in the database!"

        insert_sql = "INSERT INTO core_facts2memory (memory_id, core_facts_id) VALUES (?, ?);"
        cursor.execute(insert_sql, memory_id, core_facts_id)
        conn.commit()

        cursor.close()
        conn.close()
        return f"Success! Memory {memory_id} linked to lore entity {core_facts_id}."

    except Exception as e:
        return f"An error occurred while linking: {str(e)}"

# Start the server
if __name__ == "__main__":
    mcp.run()
