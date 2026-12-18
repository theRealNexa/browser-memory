from pydantic import BaseModel


class TemplateFile(BaseModel):
    path: str
    purpose: str
    content: str


class TemplatesOut(BaseModel):
    files: list[TemplateFile]