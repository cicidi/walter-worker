from __future__ import annotations
from pathlib import Path
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator


class McpServer(BaseModel):
    name: str
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True


class Skill(BaseModel):
    name: str
    path: str
    description: str = ""
    enabled: bool = True
    # The folder a relative path starts at: that of the file which names the skill (config.merged_config).
    base: Path | None = Field(default=None, exclude=True)


class Permissions(BaseModel):
    allow: list[str] = Field(default_factory=list)
    deny: list[str] = Field(default_factory=list)


class ClaudeOverrides(BaseModel):
    effortLevel: str = "medium"
    skipDangerousModePermissionPrompt: bool = False
    extra: dict[str, Any] = Field(default_factory=dict)


class GeminiOverrides(BaseModel):
    extra: dict[str, Any] = Field(default_factory=dict)


class OpenCodeOverrides(BaseModel):
    # Off by default: walter-worker writes nothing for OpenCode and does not
    # import its sessions until a machine turns this on.
    enabled: bool = False
    extra: dict[str, Any] = Field(default_factory=dict)


class CoworkerConfig(BaseModel):
    version: str = "1"
    scope: str = "global"  # global | project

    mcp: list[McpServer] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    permissions: Permissions = Field(default_factory=Permissions)

    # tool-specific overrides
    claude: ClaudeOverrides = Field(default_factory=ClaudeOverrides)
    gemini: GeminiOverrides = Field(default_factory=GeminiOverrides)
    opencode: OpenCodeOverrides = Field(default_factory=OpenCodeOverrides)


# ── Project Catalog (Level 1 — Static) ──────────────────────────────────────


class KnowledgePoolEntry(BaseModel):
    url: str = ""
    path: str = ""
    type: str = ""


class GitHubRef(BaseModel):
    owner: str
    repo: str


class SlackRef(BaseModel):
    channel: str
    id: str = ""


class RedditRef(BaseModel):
    subreddit: str


class Refs(BaseModel):
    github: list[GitHubRef] = Field(default_factory=list)
    slack: list[SlackRef] = Field(default_factory=list)
    reddit: list[RedditRef] = Field(default_factory=list)


class ProjectRef(BaseModel):
    name: str


class ProjectEntry(BaseModel):
    name: str
    local_path: str
    repo: str = ""
    team: str = ""
    # Who to ask and where it runs; given to a feature's sessions, and left out of what `project sync` writes.
    owners: list[str] = Field(default_factory=list)
    oncall: str = ""
    deploy: dict[str, str] = Field(default_factory=dict)
    env: dict[str, str] = Field(default_factory=dict)
    upstream: list[ProjectRef] = Field(default_factory=list)
    downstream: list[ProjectRef] = Field(default_factory=list)
    knowledge_pool: list[KnowledgePoolEntry] = Field(default_factory=list)
    refs: Refs = Field(default_factory=Refs)
    # personal or company: what ww upgrade does with the shared file (walter-worker DSGN-U). Another value is no answer, and is kept.
    kind: str = ""


    # The catalog is also written by hand. An odd value under these keys is read as text where that loses nothing.
    @field_validator("owners", mode="before")
    @classmethod
    def _names(cls, value):
        given = value if isinstance(value, list) else [] if value is None else [value]
        if any(isinstance(v, dict) and not v.get("name") for v in given):
            raise ValueError("an owner is a text, or has a name")
        names = [str(v["name"]) if isinstance(v, dict) else str(v) for v in given]
        return [n for n in names if n.strip()]

    @field_validator("oncall", mode="before")
    @classmethod
    def _one_line(cls, value):
        if isinstance(value, dict):
            raise ValueError("must be a text")
        return "" if value is None else ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)

    @field_validator("kind", mode="before")
    @classmethod
    def _any(cls, value):
        return "" if value is None else str(value)

    @field_validator("deploy", mode="before")
    @classmethod
    def _texts(cls, value):
        given = {} if value is None else value
        if not isinstance(given, dict):
            raise ValueError("must be a list of KEY: VALUE lines")
        return {str(k): str(v).lower() if isinstance(v, bool) else str(v) for k, v in given.items() if v is not None}


class ProjectCatalog(BaseModel):
    projects: list[ProjectEntry] = Field(default_factory=list)
    # Entries that could not be read, as they stand in the file, and what is wrong with each. A save writes them back.
    wrong: list[Any] = Field(default_factory=list, exclude=True)
    problems: list[str] = Field(default_factory=list, exclude=True)


# ── Feature (Level 2 — Dynamic) ──────────────────────────────────────────


class FeatureProjectRef(BaseModel):
    name: str
    role: str = "peer"
    branches: list[str] = Field(default_factory=list)


class LinkRef(BaseModel):
    url: str
    title: str
    description: str = ""


class Decision(BaseModel):
    date: str
    decision: str
    rationale: str = ""
    by: str = ""


class ReferenceDoc(BaseModel):
    path: str
    title: str


class Named(BaseModel):
    """A person with a role, or something the work depends on and what for."""
    name: str
    note: str = ""


class FeatureConfig(BaseModel):
    # User-editable YAML lives on disk and may carry keys this model does not
    # know (e.g. llm_effort). Pydantic's default is extra="ignore", and because
    # save_feature() writes model_dump() straight back, a plain load/save cycle
    # would silently delete them. Keep them instead.
    model_config = ConfigDict(extra="allow")

    name: str
    description: str = ""
    goal: str = ""
    approach: str = ""
    testing: str = ""
    recommended_skills: list[str] = Field(default_factory=list)
    status: str = "active"
    created: str = ""
    # The feature's one main issue, <owner>/<repo>#<number> (SDD ARD-DC).
    tracker_issue: str = ""
    projects: list[FeatureProjectRef] = Field(default_factory=list)
    # Given to every new session (SDD ARD-DD).
    people: list[Named] = Field(default_factory=list)
    dependencies: list[Named] = Field(default_factory=list)
    links: list[LinkRef] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    reference_docs: list[ReferenceDoc] = Field(default_factory=list)
    # Progress tracking — auto-scanned by `ww status`
    artifacts: dict[str, list[str]] = Field(default_factory=dict)
    remaining: list[str] = Field(default_factory=list)
