"""Verify the public LangChain tool and Search backend against mocked HTTP."""

import asyncio
import json
from decimal import Decimal
from unittest.mock import patch

import pytest
import requests
from pydantic import ValidationError

from langchain_websearch import QueritSearchBackend, SearchResult, WebSearchTool


def search_response(**data):
    response = requests.Response()
    response.status_code = 200
    response.headers["Content-Type"] = "application/json"
    response._content = json.dumps(data).encode()
    return response


def test_tool_sends_search_count_and_options_and_renders_content(monkeypatch):
    monkeypatch.setenv("QUERIT_API_KEY", "test-key")
    tool = WebSearchTool(
        num_results=75,
        options={
            "need_content": True,
            "content_max_chars": 1000,
            "need_markdown": True,
            "chunks_per_doc": 1,
            "highlights": {"query": "eligibility", "max_characters": 300},
            "filters": {
                "timeRange": {"date": "d7"},
                "sites": {"include": ["a.example"]},
            },
            "rank": {"preference": "freshness"},
        },
    )
    with patch("langchain_websearch.querit_search.requests.post") as post:
        post.return_value = search_response(
            results={
                "result": [
                    {
                        "url": "https://a.example",
                        "snippet": "Preview text",
                        "highlights": ["Relevant passage"],
                        "snippet_markdown": ["**Preview**"],
                        "content_markdown": "# Page text",
                    },
                    {"sentence": ["A sentence without Markdown."]},
                ]
            }
        )
        output = tool.invoke("Research grants")

    assert tool.is_single_input
    assert post.call_args.args == ("https://api.querit.ai/v1/search",)
    assert post.call_args.kwargs["json"] == {
        "query": "Research grants",
        "count": 75,
        "needContent": True,
        "contentMaxChars": 1000,
        "needMarkdown": True,
        "chunksPerDoc": 1,
        "highlights": {"query": "eligibility", "maxCharacters": 300},
        "filters": {"timeRange": {"date": "d7"}, "sites": {"include": ["a.example"]}},
        "rank": {"preference": "freshness"},
    }
    assert "1. https://a.example" in output
    assert "**Preview**" in output
    assert "Relevant passage" in output
    assert "# Page text" in output
    assert "A sentence without Markdown." in output


def test_search_backend_exposes_metadata_without_changing_list_return():
    backend = QueritSearchBackend(api_key="test-key")
    with patch("langchain_websearch.querit_search.requests.post") as post:
        post.return_value = search_response(
            cost={"currency": "USD", "total": 0.000001},
            search_id=42,
            took="34ms",
            query_context={"query": "Python queue"},
            results={
                "result": [
                    {
                        "page_age": "2026-12-01T00:00:00Z",
                        "site_icon": "https://a.example/icon.png",
                        "sentence": ["A code result."],
                    },
                    {"title": "Another result"},
                ]
            },
        )
        response = backend.search_response(
            "Python queue",
            num_results=1,
            options={
                "highlights": True,
                "filters": {
                    "vertical": "code",
                    "resourceTags": {"include": ["github"]},
                },
                "offset": 10,
            },
        )
        legacy_results = backend.search("Python queue", 1)

    assert post.call_args_list[0].kwargs["json"] == {
        "query": "Python queue",
        "count": 1,
        "highlights": True,
        "filters": {"vertical": "code", "resourceTags": {"include": ["github"]}},
        "from": 10,
    }
    assert post.call_args.kwargs["json"] == {"query": "Python queue", "count": 1}
    assert response.cost.total == Decimal("0.000001")
    assert response.took == "34ms"
    assert response.search_id == 42
    assert response.query_context == {"query": "Python queue"}
    assert (
        response.results
        == legacy_results
        == [
            SearchResult(
                title="",
                link="",
                snippet="",
                display_link="",
                position=1,
                page_age="2026-12-01T00:00:00Z",
                site_icon="https://a.example/icon.png",
                sentence=["A code result."],
            )
        ]
    )


@pytest.mark.parametrize("invalid", [0, 1_000_001, 1.5, "20", True])
def test_invalid_search_body_limits_are_rejected(invalid):
    with pytest.raises(ValidationError, match=r"options\.content_max_chars"):
        WebSearchTool(options={"content_max_chars": invalid})


def test_ranking_is_rejected_for_code_queries():
    with pytest.raises(ValidationError, match="unavailable for code search"):
        WebSearchTool(
            options={
                "filters": {"vertical": "code"},
                "rank": {"preference": "freshness"},
            }
        )


def test_async_search_reports_api_level_error(monkeypatch):
    monkeypatch.setenv("QUERIT_API_KEY", "test-key")
    with patch("langchain_websearch.querit_search.requests.post") as post:
        post.return_value = search_response(
            error_code=429, error_msg="Rate limit exceeded", search_id=43
        )
        output = asyncio.run(WebSearchTool().ainvoke("Search query"))

    assert "Search failed" in output
    assert "Rate limit exceeded" in output
    assert "search_id=43" in output
