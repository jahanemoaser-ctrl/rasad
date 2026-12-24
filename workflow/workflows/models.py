from pydantic import BaseModel, Field


class RawItem(BaseModel):
    source_name: str
    source_url: str
    feed_url: str
    title: str
    content: str
    published_at: str | None = None


class FetchResult(BaseModel):
    source_name: str
    items: list[RawItem] = Field(default_factory=list)
    error: str | None = None


class TranslatedItem(BaseModel):
    title: str
    content: str
    excerpt: str
    category: str
    source_name: str
    source_url: str


class PublishResult(BaseModel):
    source_url: str
    status: str
    post_id: int | None = None


class RasadInput(BaseModel):
    max_per_site: int = Field(default=3, ge=1, le=20)
    max_total: int = Field(default=25, ge=1, le=200)
    dry_run: bool = False


class RasadReport(BaseModel):
    sources: int = 0
    fetched: int = 0
    existing: int = 0
    translated: int = 0
    published: int = 0
    errors: list[str] = Field(default_factory=list)
