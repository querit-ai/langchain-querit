"""
LangChain WebSearch Tool
A powerful search tool for LangChain using Querit Search API.
"""

from .core import (
    ContentMeta,
    ContentResult,
    ContentStatus,
    ContentsInput,
    ContentsResponse,
    RequestCost,
    SearchResponse,
    SearchResult,
    WebContentsTool,
    WebSearchTool,
)
from .options import ContentsOptions, HighlightOptions, SearchOptions, SearchRank
from .querit_contents import QueritContentsBackend
from .querit_search import QueritSearchBackend

__version__ = "0.0.3"
__all__ = [
    "WebSearchTool",
    "SearchResult",
    "SearchResponse",
    "SearchOptions",
    "SearchRank",
    "QueritSearchBackend",
    "WebContentsTool",
    "ContentResult",
    "ContentMeta",
    "ContentStatus",
    "ContentsInput",
    "ContentsResponse",
    "ContentsOptions",
    "QueritContentsBackend",
    "HighlightOptions",
    "RequestCost",
]
