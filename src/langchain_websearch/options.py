"""Optional request settings for the Querit Search and Contents APIs."""

from typing import Annotated, Any, Dict, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

ContentLimit = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
HighlightLimit = Annotated[int, Field(strict=True, ge=100, le=8_000)]


class HighlightOptions(BaseModel):
    """Choose the topic and character budget for relevant passages."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    query: Optional[str] = None
    max_characters: Optional[HighlightLimit] = Field(None, alias="maxCharacters")


class SearchRank(BaseModel):
    """A ranking factor to boost in Search results."""

    model_config = ConfigDict(extra="forbid")

    preference: Literal["relevance", "freshness"]


class SearchOptions(BaseModel):
    """Search request options, apart from the query and result count."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    need_content: Optional[bool] = Field(None, alias="needContent")
    need_markdown: Optional[bool] = Field(None, alias="needMarkdown")
    content_max_chars: Optional[ContentLimit] = Field(None, alias="contentMaxChars")
    highlights: Optional[Union[bool, HighlightOptions]] = None
    chunks_per_doc: Optional[int] = Field(None, alias="chunksPerDoc", le=3)
    filters: Optional[Dict[str, Any]] = None
    rank: Optional[SearchRank] = None
    offset: Optional[int] = Field(None, alias="from", ge=0)

    @model_validator(mode="after")
    def _validate_rank(self) -> "SearchOptions":
        if self.rank is not None and (self.filters or {}).get("vertical") == "code":
            raise ValueError(
                "Search ranking preferences are unavailable for code search."
            )
        return self


class ContentsOptions(BaseModel):
    """Optional body length and highlight settings for Contents."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    content_max_chars: Optional[ContentLimit] = Field(None, alias="contentMaxChars")
    highlights: Optional[HighlightOptions] = None
