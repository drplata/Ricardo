"""
Memory Retriever

Retrieves the most relevant memories for injection into agent prompts.

Composite relevance score per memory:
    composite = (fts_rank × 0.5) + (tag_overlap_count × 0.3) + (relevance_score × 0.2)

The retriever returns memories sorted descending by composite score.
The ContextManager then prunes this list to fit within the 110K token budget.

get_memory tool: retrieves a single memory by ID (used by DesignAgent/ReviewAgent).
"""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.database.sdlc_models import SDLCMemory, SDLCMemoryType
from src.utils.logger import get_logger

logger = get_logger(__name__)

_MAX_MEMORIES = 20  # Retrieve at most this many for pruning


def retrieve_memories(
    db: Session,
    query_text: str,
    tags: list[str] | None = None,
    memory_types: list[SDLCMemoryType | str] | None = None,
    top_k: int = _MAX_MEMORIES,
) -> list[dict[str, Any]]:
    """
    Retrieve the top-K most relevant memories using composite scoring.

    Args:
        db: SQLAlchemy session.
        query_text: Free-text query for FTS ranking.
        tags: Tag list for overlap scoring.
        memory_types: Filter to specific memory types.
        top_k: Maximum memories to return (default 20).

    Returns:
        List of memory dicts sorted descending by composite score.
        Each dict has: id, memory_type, title, content, tags,
                       relevance_score, fts_rank, tag_overlap, composite_score.
    """
    tag_list = tags or []
    type_filters = [t.value if isinstance(t, SDLCMemoryType) else t for t in (memory_types or [])]

    # Build FTS query — convert free text to tsquery by joining with &
    fts_query = (
        " & ".join(w for w in query_text.split() if len(w) >= 3)
        if query_text.strip()
        else "placeholder"
    )

    # Tag overlap: use parameterised array binding (prevents SQL injection)
    if tag_list:
        tag_overlap_expr = (
            "(SELECT count(*) FROM jsonb_array_elements_text(tags) t "
            "WHERE t.value = ANY(:tag_array))::float"
        )
    else:
        tag_overlap_expr = "0.0"

    # Type filter: use parameterised ANY() binding (prevents SQL injection)
    type_filter_sql = ""
    if type_filters:
        type_filter_sql = "AND memory_type = ANY(:type_array)"

    sql = text(f"""
        SELECT
            id,
            memory_type,
            title,
            content,
            tags,
            relevance_score,
            CASE
                WHEN keywords @@ plainto_tsquery('english', :fts_query)
                THEN ts_rank(keywords, plainto_tsquery('english', :fts_query))
                ELSE 0.0
            END AS fts_rank,
            {tag_overlap_expr} AS tag_overlap,
            (
                CASE
                    WHEN keywords @@ plainto_tsquery('english', :fts_query)
                    THEN ts_rank(keywords, plainto_tsquery('english', :fts_query))
                    ELSE 0.0
                END * 0.5
                + ({tag_overlap_expr}) * 0.3
                + CAST(relevance_score AS float) * 0.2
            ) AS composite_score
        FROM sdlc_memories
        WHERE is_deleted = false
          {type_filter_sql}
        ORDER BY composite_score DESC
        LIMIT :top_k
    """)

    # Build parameterised bindings — never interpolate user input into SQL
    params: dict[str, Any] = {"fts_query": fts_query, "top_k": top_k}
    if tag_list:
        params["tag_array"] = tag_list
    if type_filters:
        params["type_array"] = type_filters

    rows = db.execute(sql, params).fetchall()

    memories = []
    for row in rows:
        memories.append(
            {
                "id": row.id,
                "memory_type": row.memory_type,
                "title": row.title,
                "content": row.content,
                "tags": row.tags if isinstance(row.tags, list) else [],
                "relevance_score": float(row.relevance_score),
                "fts_rank": float(row.fts_rank),
                "tag_overlap": float(row.tag_overlap),
                "composite_score": float(row.composite_score),
            }
        )

    logger.debug(
        "retrieve_memories: query=%r tags=%s types=%s → %d results",
        query_text[:40],
        tag_list,
        type_filters,
        len(memories),
    )
    return memories


def get_memory(db: Session, memory_id: int) -> dict[str, Any] | None:
    """
    Retrieve a single memory by ID.
    Used by DesignAgent and ReviewAgent via the get_memory tool.
    """
    mem = (
        db.query(SDLCMemory)
        .filter(SDLCMemory.id == memory_id, SDLCMemory.is_deleted.is_(False))
        .first()
    )
    if not mem:
        return None
    return {
        "id": mem.id,
        "memory_type": mem.memory_type,
        "title": mem.title,
        "content": mem.content,
        "tags": mem.tags,
        "relevance_score": float(mem.relevance_score),
        "pattern_count": mem.pattern_count,
        "is_pattern_alert": mem.is_pattern_alert,
        "created_at": mem.created_at.isoformat() if mem.created_at else None,
    }


def search_memories(
    db: Session,
    query: str,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """
    Simple FTS-based memory search for the CLI memory search command.
    Returns memories sorted by FTS rank.
    """
    return retrieve_memories(db=db, query_text=query, top_k=limit)
