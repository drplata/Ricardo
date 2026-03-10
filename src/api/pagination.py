"""Reusable pagination utilities for API list endpoints.

Provides ``PaginationParams`` (a FastAPI dependency) and a standalone
``paginate_response`` helper so that every list endpoint returns a
consistent envelope::

    {
        "<key>": [...],
        "pagination": {
            "page": 1,
            "page_size": 20,
            "total": 150,
            "total_pages": 8,
            "has_next": true,
            "has_previous": false
        }
    }
"""

from fastapi import Query
from pydantic import BaseModel


class PaginationMeta(BaseModel):
    """Standard pagination metadata included in every paginated response."""

    page: int
    page_size: int
    total: int
    total_pages: int
    has_next: bool
    has_previous: bool


class PaginationParams:
    """FastAPI dependency for pagination query parameters.

    Usage::

        @router.get("/items")
        async def list_items(pagination: PaginationParams = Depends()):
            query = select(Item)
            total = query.count()
            items = (
                query.offset(pagination.offset)
                .limit(pagination.limit)
                .all()
            )
            return pagination.response(items, total, key="items")

    The ``response()`` helper builds the standard paginated envelope so
    callers don't need to import ``paginate_response`` separately.
    """

    def __init__(
        self,
        page: int = Query(1, ge=1, description="Page number (1-indexed)"),
        page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    ):
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        """SQL OFFSET calculated from *page* and *page_size*."""
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        """SQL LIMIT — alias for ``page_size``."""
        return self.page_size

    def response(self, items: list, total: int, *, key: str = "items") -> dict:
        """Build a standardised paginated response dict.

        Parameters
        ----------
        items:
            The page of results.
        total:
            Total number of rows matching the query (before pagination).
        key:
            Top-level key for the items list (e.g. ``"portfolios"``).
        """
        return paginate_response(
            items=items,
            total=total,
            page=self.page,
            page_size=self.page_size,
            key=key,
        )


def paginate_response(
    items: list,
    total: int,
    page: int,
    page_size: int,
    *,
    key: str = "items",
) -> dict:
    """Build a standard paginated response dict.

    Returns::

        {
            "<key>": [...],
            "total": 150,
            "page": 1,
            "page_size": 20,
            "total_pages": 8,
            "has_next": True,
            "has_prev": False
        }

    Parameters
    ----------
    items:
        The slice of results for the current page.
    total:
        Total number of rows matching the query (before pagination).
    page:
        Current 1-indexed page number.
    page_size:
        Number of items per page.
    key:
        Top-level key for the items list.
    """
    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        key: items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1,
    }
