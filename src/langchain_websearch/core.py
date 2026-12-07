"""
Core components for LangChain WebSearch Tool.
"""

from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional, Type

import requests
from langchain.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from .options import ContentsOptions, SearchOptions


def _read_response(response: requests.Response) -> Dict[str, Any]:
    """Check both result codes and retain the precision of request costs."""
    response.raise_for_status()
    data = response.json(parse_float=Decimal)
    code = data.get("error_code")
    if code is not None and code != 200:
        error = data.get("error_msg") or "Querit request failed"
        raise requests.HTTPError(
            f"Querit error {code}: {error} (search_id={data.get('search_id')})",
            response=response,
        )
    return data


class RequestCost(BaseModel):
    """Total charge for a Querit request in USD."""

    currency: Literal["USD"]
    total: Decimal = Field(ge=0)


class _QueritResponse(BaseModel):
    """Metadata shared by Search and Contents responses."""

    error_code: Optional[int] = None
    error_msg: Optional[str] = None
    search_id: Optional[int] = None
    cost: Optional[RequestCost] = None


class SearchResult(BaseModel):
    """Search result model."""

    title: str
    link: str
    snippet: str
    display_link: str
    position: int
    page_age: Optional[str] = None
    site_icon: Optional[str] = None
    sentence: Optional[List[str]] = None
    highlights: Optional[List[str]] = None
    snippet_markdown: Optional[List[str]] = None
    content_markdown: Optional[str] = None


class SearchResponse(_QueritResponse):
    """Search results with the request's metadata and optional charge."""

    results: List[SearchResult]
    took: Optional[str] = None
    query_context: Optional[Dict[str, Any]] = None


class WebSearchTool(BaseTool):
    """LangChain tool for web search functionality using Querit Search API."""

    name: str = "web_search"
    description: str = (
        "A tool for searching the web using Querit Search API. "
        "Useful for finding up-to-date information, news, and facts. "
        "Input should be a search query string."
    )

    num_results: int = Field(default=10, ge=1, le=100)
    region: str = Field(default="en-US")  # 保留但不使用
    safe_search: bool = Field(default=True)  # 保留但不使用
    options: Optional[SearchOptions] = None

    # Declared explicitly so the assignment in __init__ also works under the
    # pydantic v1 semantics that older langchain-core releases are built on.
    _backend_instance: Any = PrivateAttr(default=None)

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # 延迟导入以避免循环导入
        from .querit_search import QueritSearchBackend

        self._backend_instance = QueritSearchBackend()

    def _run(self, query: str) -> str:
        """Execute the search and return formatted results."""
        try:
            results = self._backend_instance.search(
                query=query, num_results=self.num_results, options=self.options
            )

            if not results:
                return "No search results found."

            return self._format_results(results)

        except Exception as e:
            return f"Search failed: {str(e)}"

    def _format_results(self, results: List[SearchResult]) -> str:
        """Format search results into a readable string."""
        formatted = []
        for i, result in enumerate(results, 1):
            formatted.append(f"{i}. {result.title or result.link or 'Untitled'}")
            formatted.append(f"   URL: {result.link}")
            formatted.append(f"   Preview: {result.snippet}")

            if result.snippet_markdown:
                formatted.append("   Markdown preview:")
                formatted.extend(result.snippet_markdown)
            if result.highlights:
                formatted.append("   Highlights:")
                formatted.extend(result.highlights)
            if result.content_markdown:
                formatted.append("   Markdown content:")
                formatted.append(result.content_markdown)
            elif result.sentence:
                formatted.append("   Content:")
                formatted.extend(result.sentence)

            formatted.append("")

        return "\n".join(formatted)

    # _arun is intentionally not overridden: BaseTool's default already offloads
    # _run to a thread executor, whereas awaiting _run directly would block the
    # event loop for the whole HTTP call.


class ContentMeta(BaseModel):
    """Extra metadata for a fetched page, returned when extras_meta is enabled."""

    title: str = ""
    url: str = ""
    publish_time: str = ""
    site_name: str = ""
    site_icon: str = ""


class ContentResult(BaseModel):
    """Fetched web page content model."""

    id: str
    url: str
    content: str
    status: str  # "success" | "failed" | "unknown"
    meta: Optional[ContentMeta] = None
    highlights: Optional[List[str]] = None


class ContentStatus(BaseModel):
    """Crawl outcome for an entry, sometimes returned without an ID."""

    id: Optional[str] = None
    status: str


class ContentsResponse(_QueritResponse):
    """Fetched pages, per-URL outcomes and request metadata."""

    results: List[ContentResult]
    statuses: List[ContentStatus]
    search_time: Optional[int] = None


class ContentsInput(BaseModel):
    """Input schema for WebContentsTool."""

    urls: List[str] = Field(
        ..., description="A list of 1 to 10 URLs to fetch page content from."
    )


class WebContentsTool(BaseTool):
    """LangChain tool for fetching page content using Querit Contents API."""

    name: str = "web_contents"
    description: str = (
        "A tool for fetching the full content of web pages using Querit Contents "
        "API. Useful when you already have URLs and need their actual text. "
        "Input should be a list of 1 to 10 URLs."
    )
    args_schema: Type[BaseModel] = ContentsInput

    format: Literal["text", "markdown", "html"] = Field(default="markdown")
    crawl_timeout: int = Field(default=10, ge=1, le=60)
    extras_meta: bool = Field(default=False)
    options: Optional[ContentsOptions] = None

    _backend_instance: Any = PrivateAttr(default=None)

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # 延迟导入以避免循环导入
        from .querit_contents import QueritContentsBackend

        self._backend_instance = QueritContentsBackend()

    def _run(self, urls: List[str]) -> str:
        """Fetch page content and return formatted results."""
        response = self._backend_instance.fetch_response(
            urls=urls,
            format=self.format,
            crawl_timeout=self.crawl_timeout,
            extras_meta=self.extras_meta,
            options=self.options,
        )

        output = (
            self._format_results(response.results)
            if response.results
            else "No content retrieved."
        )
        unidentified = [item.status for item in response.statuses if item.id is None]
        if unidentified:
            output += f"\nCrawl statuses without IDs: {', '.join(unidentified)}."
        return output

    def _format_results(self, results: List[ContentResult]) -> str:
        """Format fetched contents into a readable string."""
        formatted = []
        for i, result in enumerate(results, 1):
            succeeded = result.status.lower() == "success"
            label = result.status if succeeded else result.status.upper()
            formatted.append(f"{i}. {result.url}  [{label}]")

            if result.meta is not None:
                if result.meta.title:
                    formatted.append(f"   Title: {result.meta.title}")
                if result.meta.site_name:
                    formatted.append(f"   Site: {result.meta.site_name}")
                if result.meta.publish_time:
                    formatted.append(f"   Published: {result.meta.publish_time}")

            if result.content:
                formatted.append(f"   Content ({len(result.content)} chars):")
                formatted.append(result.content)
            elif succeeded:
                # Distinguish "crawled but empty" from "could not be crawled".
                formatted.append("   Content is empty.")
            else:
                formatted.append("   No content retrieved.")

            if result.highlights:
                formatted.append("   Highlights:")
                formatted.extend(result.highlights)

            formatted.append("")

        return "\n".join(formatted)

    # See the note on WebSearchTool: BaseTool's default _arun already offloads
    # _run to a thread executor, which matters more here because a contents
    # request can legitimately take a minute.
