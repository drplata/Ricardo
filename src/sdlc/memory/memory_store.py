"""
Memory Store

Handles writing new memories to sdlc_memories and running pattern detection.

Pattern detection: if >= SDLC_MEMORY_PATTERN_THRESHOLD (default 3) memories
share the same memory_type and tag overlap within 90 days, set
is_pattern_alert=True and upsert a row in sdlc_patterns.

Weekly relevance decay (called by Celery beat):
    score = score * SDLC_MEMORY_RELEVANCE_DECAY_RATE (default 0.95)
    for memories older than 30 days.
    Soft-delete if score drops below 0.10.
"""

import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.database.sdlc_models import (
    SDLCMemory,
    SDLCMemoryType,
    SDLCPattern,
    SDLCPatternType,
    SDLCSeverity,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

_PATTERN_THRESHOLD = int(os.environ.get("SDLC_MEMORY_PATTERN_THRESHOLD", "3"))
_DECAY_RATE = float(os.environ.get("SDLC_MEMORY_RELEVANCE_DECAY_RATE", "0.95"))
_DECAY_MIN_SCORE = 0.10
_DECAY_AFTER_DAYS = 30
_PATTERN_WINDOW_DAYS = 90


def save_memory(
    db: Session,
    memory_type: SDLCMemoryType | str,
    title: str,
    content: str,
    tags: list[str],
    keywords_raw: str = "",
    source_agent: str = "",
    source_run_id: str = "",
) -> SDLCMemory:
    """
    Persist a new memory and run pattern detection.

    Returns:
        The created SDLCMemory ORM instance (committed).
    """
    if isinstance(memory_type, str):
        memory_type = SDLCMemoryType(memory_type)

    mem = SDLCMemory(
        memory_type=memory_type,
        title=title,
        content=content,
        tags=tags,
        keywords_raw=keywords_raw or f"{title} {' '.join(tags)}",
        source_agent=source_agent,
        source_run_id=source_run_id,
        relevance_score=1.0,
        pattern_count=1,
        is_pattern_alert=False,
    )
    db.add(mem)
    db.flush()  # get id without committing

    # Detect patterns after save
    _detect_patterns(db, mem)

    db.commit()
    db.refresh(mem)
    logger.info("save_memory: id=%d type=%s title=%r", mem.id, mem.memory_type, mem.title)
    return mem


def _detect_patterns(db: Session, new_memory: SDLCMemory) -> None:
    """
    Check if the new memory triggers a pattern alert.

    A pattern is triggered when >= _PATTERN_THRESHOLD memories share:
    - the same memory_type
    - at least one overlapping tag
    - created_at within the last _PATTERN_WINDOW_DAYS days
    """
    if not new_memory.tags:
        return

    cutoff = datetime.now(UTC) - timedelta(days=_PATTERN_WINDOW_DAYS)

    # Find memories with same type + tag overlap in the window
    # Using a raw SQL approach to query JSONB array overlap in PostgreSQL
    similar_memories = (
        db.query(SDLCMemory)
        .filter(
            SDLCMemory.memory_type == new_memory.memory_type,
            SDLCMemory.is_deleted.is_(False),
            SDLCMemory.created_at >= cutoff,
            SDLCMemory.id != new_memory.id,
        )
        .all()
    )

    # Filter by tag overlap in Python (JSONB array overlap could also be done via SQL)
    new_tag_set = set(new_memory.tags)
    overlapping = [m for m in similar_memories if new_tag_set & set(m.tags or [])]

    if len(overlapping) + 1 < _PATTERN_THRESHOLD:
        return

    # Pattern threshold met — mark memories and upsert pattern
    all_in_pattern = overlapping + [new_memory]
    shared_tags = list(new_tag_set)
    for m in overlapping:
        shared_tags = [t for t in shared_tags if t in (m.tags or [])]

    # Mark memories as pattern alerts
    for m in all_in_pattern:
        m.is_pattern_alert = True
        m.pattern_count = len(all_in_pattern)

    # Determine pattern type and severity from memory_type
    pattern_type, severity = _classify_pattern(new_memory.memory_type)

    # Check if a pattern for this type + tags already exists
    existing = (
        db.query(SDLCPattern)
        .filter(
            SDLCPattern.pattern_type == pattern_type,
            SDLCPattern.is_resolved.is_(False),
        )
        .first()
    )

    if existing:
        existing.occurrence_count = len(all_in_pattern)
        existing.source_memory_ids = [m.id for m in all_in_pattern]
        existing.updated_at = datetime.now(UTC)
        logger.info(
            "Pattern updated: type=%s occurrences=%d", pattern_type, existing.occurrence_count
        )
    else:
        pattern = SDLCPattern(
            pattern_type=pattern_type,
            title=f"Recurring {new_memory.memory_type.value.replace('_', ' ')} pattern detected",
            description=(
                f"{len(all_in_pattern)} similar memories of type "
                f"'{new_memory.memory_type.value}' with shared tags: "
                f"{', '.join(shared_tags or new_memory.tags)}"
            ),
            severity=severity,
            occurrence_count=len(all_in_pattern),
            source_memory_ids=[m.id for m in all_in_pattern],
            tags=shared_tags or new_memory.tags,
        )
        db.add(pattern)
        logger.warning(
            "New pattern alert: type=%s severity=%s tags=%s",
            pattern_type,
            severity,
            shared_tags,
        )


def _classify_pattern(memory_type: SDLCMemoryType) -> tuple[SDLCPatternType, SDLCSeverity]:
    """Map a memory type to pattern type and default severity."""
    mapping = {
        SDLCMemoryType.BUG_FIX: (SDLCPatternType.RECURRING_BUG, SDLCSeverity.HIGH),
        SDLCMemoryType.DEPLOYMENT_OUTCOME: (SDLCPatternType.DEPLOYMENT_RISK, SDLCSeverity.HIGH),
        SDLCMemoryType.CODE_REVIEW: (SDLCPatternType.TEST_GAP, SDLCSeverity.MEDIUM),
        SDLCMemoryType.SECURITY_FINDING: (SDLCPatternType.SECURITY_SMELL, SDLCSeverity.CRITICAL),
        SDLCMemoryType.COMPLIANCE_FINDING: (SDLCPatternType.COMPLIANCE_GAP, SDLCSeverity.CRITICAL),
        SDLCMemoryType.PERFORMANCE_IMPROVEMENT: (
            SDLCPatternType.PERFORMANCE_ANTIPATTERN,
            SDLCSeverity.MEDIUM,
        ),
        SDLCMemoryType.ARCHITECTURAL_DECISION: (SDLCPatternType.RECURRING_BUG, SDLCSeverity.LOW),
    }
    return mapping.get(memory_type, (SDLCPatternType.RECURRING_BUG, SDLCSeverity.MEDIUM))


def run_relevance_decay(db: Session) -> dict[str, int]:
    """
    Apply weekly relevance decay to memories older than 30 days.

    Called by Celery beat (sdlc-pattern-decay, daily 05:00 UTC).

    Returns:
        Dict with: decayed_count (int), soft_deleted_count (int).
    """
    cutoff = datetime.now(UTC) - timedelta(days=_DECAY_AFTER_DAYS)

    # Bulk decay via SQL for performance
    decayed = db.execute(
        text(
            """
            UPDATE sdlc_memories
            SET relevance_score = GREATEST(relevance_score * :rate, 0.0),
                updated_at = now()
            WHERE created_at < :cutoff
              AND is_deleted = false
              AND relevance_score > :min_score
            RETURNING id
            """
        ),
        {"rate": _DECAY_RATE, "cutoff": cutoff, "min_score": _DECAY_MIN_SCORE},
    )
    decayed_count = decayed.rowcount

    # Soft-delete memories that have decayed below threshold
    deleted = db.execute(
        text(
            """
            UPDATE sdlc_memories
            SET is_deleted = true,
                updated_at = now()
            WHERE relevance_score < :min_score
              AND is_deleted = false
            RETURNING id
            """
        ),
        {"min_score": _DECAY_MIN_SCORE},
    )
    soft_deleted_count = deleted.rowcount

    db.commit()
    logger.info(
        "run_relevance_decay: decayed=%d soft_deleted=%d", decayed_count, soft_deleted_count
    )
    return {"decayed_count": decayed_count, "soft_deleted_count": soft_deleted_count}
