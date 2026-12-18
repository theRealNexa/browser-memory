from pydantic import BaseModel


class GitHubStatus(BaseModel):
    full_name: str
    default_branch: str
    private: bool
    token_configured: bool