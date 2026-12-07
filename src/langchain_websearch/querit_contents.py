"""
Querit Contents backend implementation.
"""

import os
from typing import Any, Dict, List, Optional, Set, Union

import requests

from .core import (
    ContentMeta,
    ContentResult,
    ContentStatus,
    ContentsResponse,
    _read_response,
)
from .options import ContentsOptions


class QueritContentsBackend:
    """Querit Contents API backend."""

    BASE_URL = "https://api.querit.ai/v1/contents"
    MAX_URLS = 10
    CONNECT_TIMEOUT = 10
    VALID_STATUSES = ("success", "failed")

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("QUERIT_API_KEY")

    def validate_credentials(self) -> bool:
        """Validate Querit API credentials."""
        return bool(self.api_key)

    def fetch(
        self,
        urls: List[str],
        format: str = "markdown",
        crawl_timeout: int = 10,
        extras_meta: bool = False,
        *,
        options: Optional[Union[ContentsOptions, Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> List[ContentResult]:
        """Return fetched pages as a list, including identified crawl failures."""
        return self.fetch_response(
            urls, format, crawl_timeout, extras_meta, options=options
        ).results

    def fetch_response(
        self,
        urls: List[str],
        format: str = "markdown",
        crawl_timeout: int = 10,
        extras_meta: bool = False,
        *,
        options: Optional[Union[ContentsOptions, Dict[str, Any]]] = None,
    ) -> ContentsResponse:
        """Fetch pages with all crawl outcomes, request metadata and charge."""
        # Validate the input shape before the credential check, so a bad URL list
        # is not reported as a missing key.
        if not urls:
            raise ValueError("At least one URL is required.")

        if len(urls) > self.MAX_URLS:
            raise ValueError(
                f"Too many URLs: {len(urls)}. "
                f"Querit Contents API accepts at most {self.MAX_URLS} URLs."
            )

        if format not in ("text", "markdown", "html"):
            raise ValueError("format must be text, markdown or html.")
        if type(crawl_timeout) is not int or not 1 <= crawl_timeout <= 60:
            raise ValueError("crawl_timeout must be an integer from 1 to 60 seconds.")

        settings = ContentsOptions.model_validate(
            options if options is not None else {}
        )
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
            "urls": urls,
            "format": format,
            "crawlTimeout": crawl_timeout,
            "extrasMeta": extras_meta,
            **settings.model_dump(by_alias=True, exclude_none=True),
        }

        # requests applies a single scalar to both the connect and the read
        # timeout, so pass an explicit pair. crawlTimeout is per page, so the
        # read budget has to scale with the number of pages requested.
        response = requests.post(
            self.BASE_URL,
            headers=headers,
            json=payload,
            timeout=(self.CONNECT_TIMEOUT, crawl_timeout * len(urls) + 30),
        )
        return self._parse(_read_response(response))

    def _parse(self, data: Dict[str, Any]) -> ContentsResponse:
        """Parse pages and preserve crawl outcomes that have no matching page."""
        statuses = [
            ContentStatus(
                id=str(item["id"]) if item.get("id") else None,
                status=self._normalise_status(item.get("status")),
            )
            for item in data.get("statuses") or []
        ]

        # Content and success/failure arrive in two separate arrays that are
        # correlated by id. Preserve unidentified statuses separately.
        status_by_id = {
            item.id: item.status for item in statuses if item.id is not None
        }

        results: List[ContentResult] = []
        seen: Set[str] = set()

        for item in data.get("results") or []:
            item_id = str(item.get("id") or "")
            if item_id:
                seen.add(item_id)
            results.append(
                ContentResult(
                    id=item_id,
                    url=item.get("url") or "",
                    content=item.get("content") or "",
                    status=status_by_id.get(item_id, "unknown"),
                    meta=self._parse_meta(item.get("extrasMeta")),
                    highlights=item.get("highlights"),
                )
            )

        # An id present in statuses but missing from results would otherwise
        # vanish, silently returning fewer URLs than were requested.
        for item_id, status in status_by_id.items():
            if item_id not in seen:
                results.append(
                    ContentResult(id=item_id, url="", content="", status=status)
                )

        return ContentsResponse.model_validate(
            {
                **data,
                "results": results,
                "statuses": statuses,
                "search_time": data.get("searchTime"),
            }
        )

    @classmethod
    def _normalise_status(cls, value: Any) -> str:
        """Map the server-reported status onto success / failed / unknown."""
        status = str(value or "").strip().lower()
        return status if status in cls.VALID_STATUSES else "unknown"

    @staticmethod
    def _parse_meta(extras: Optional[Dict[str, Any]]) -> Optional[ContentMeta]:
        """Build ContentMeta from the extrasMeta payload, if present."""
        if not extras:
            return None

        return ContentMeta(
            title=extras.get("title") or "",
            url=extras.get("url") or "",
            publish_time=extras.get("publishTime") or "",
            site_name=extras.get("siteName") or "",
            site_icon=extras.get("siteIcon") or "",
        )
