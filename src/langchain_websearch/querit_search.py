"""
Querit Search backend implementation.
"""

import os
from typing import Any, Dict, List, Optional, Union

import requests

from .core import SearchResponse, SearchResult, _read_response
from .options import SearchOptions


class QueritSearchBackend:
    """Querit Search API backend."""

    BASE_URL = "https://api.querit.ai/v1/search"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("QUERIT_API_KEY")

    def validate_credentials(self) -> bool:
        """Validate Querit API credentials."""
        return bool(self.api_key)

    def search(
        self,
        query: str,
        num_results: int = 10,
        *,
        options: Optional[Union[SearchOptions, Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> List[SearchResult]:
        """Return Search results as a list."""
        return self.search_response(query, num_results, options=options).results

    def search_response(
        self,
        query: str,
        num_results: int = 10,
        *,
        options: Optional[Union[SearchOptions, Dict[str, Any]]] = None,
    ) -> SearchResponse:
        """Run Search and return the results, request ID, timing and charge."""
        if type(num_results) is not int or not 1 <= num_results <= 100:
            raise ValueError("num_results must be an integer from 1 to 100.")

        settings = SearchOptions.model_validate(options if options is not None else {})
        if not self.validate_credentials():
            raise ValueError(
                "Querit API key not found. "
                "Please set QUERIT_API_KEY environment variable."
            )

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        payload = {
            "query": query,
            "count": num_results,
            **settings.model_dump(by_alias=True, exclude_none=True),
        }

        response = requests.post(
            self.BASE_URL, headers=headers, json=payload, timeout=30
        )
        data = _read_response(response)
        items = (data.get("results") or {}).get("result") or []
        results = [
            SearchResult(
                title=item.get("title") or "",
                link=item.get("url") or "",
                snippet=item.get("snippet") or "",
                display_link=item.get("site_name") or "",
                position=position,
                page_age=item.get("page_age"),
                site_icon=item.get("site_icon"),
                sentence=item.get("sentence"),
                highlights=item.get("highlights"),
                snippet_markdown=item.get("snippet_markdown"),
                content_markdown=item.get("content_markdown"),
            )
            for position, item in enumerate(items[:num_results], start=1)
        ]
        return SearchResponse.model_validate({**data, "results": results})
