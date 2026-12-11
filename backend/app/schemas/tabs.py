from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .accounts import Provider

PageType = Literal["conversation", "home", "other", "unknown"]


class TabReport(BaseModel):
    """The minimum tab metadata needed for counting and display."""

    model_config = ConfigDict(extra="forbid")

    # Unique only within one browser installation; Chrome tab IDs are not global.
    tab_key: str = Field(min_length=1, max_length=64)
    provider: Provider
    url: str = Field(min_length=1, max_length=2048)
    page_type: PageType | None = None


class Snapshot(BaseModel):
    """The full list of supported tabs currently open in one Chrome profile."""

    model_config = ConfigDict(extra="forbid")

    extension_version: str | None = Field(default=None, max_length=32)
    label: str | None = Field(default=None, max_length=80)
    tabs: list[TabReport] = Field(max_length=500)

    @model_validator(mode="after")
    def unique_tab_keys(self):
        keys = [t.tab_key for t in self.tabs]
        if len(keys) != len(set(keys)):
            raise ValueError("tab_key values must be unique within a snapshot.")
        return self


class Heartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extension_version: str | None = Field(default=None, max_length=32)


class SnapshotAck(BaseModel):
    installation_id: str
    tab_count: int
    received_at: str


class TabSummary(BaseModel):
    total: int
    chatgpt: int
    claude: int
    reporting_installations: int
    stale_after_seconds: int
    last_report_at: str | None
    generated_at: str


class InstallationOut(BaseModel):
    id: str
    label: str | None
    extension_version: str | None
    created_at: str
    last_seen_at: str
    reporting: bool
    tab_count: int