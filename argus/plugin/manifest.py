"""Plugin manifest schema for Argus Phase A.a2.

Defines the Pydantic v2 models for argus-plugin.toml, including a
Discriminator-tagged union over 6 sealed capability variants.

Control-plane socket path reference (informational):
    ARGUS_CONTROL_SOCK_PATH_TEMPLATE = "/run/argus/plugins/{plugin_name}/control.sock"
    (from argus._interfaces; substituted at spawn time by the a2 supervisor)
"""

from __future__ import annotations

import os
import tomllib
from typing import Annotated, Any, Literal, Union

import tomli_w
from pydantic import BaseModel, ConfigDict, Discriminator, Field, field_validator

from argus._interfaces import (
    SPAWNING_TIMEOUT_DEFAULT_SECONDS,
    SPAWNING_TIMEOUT_MAX_SECONDS,
    SPAWNING_TIMEOUT_MIN_SECONDS,
)

# ---------------------------------------------------------------------------
# RelationshipKind — sealed at a2; TL-Permissions Phase E owns enforcement
# ---------------------------------------------------------------------------

RelationshipKind = Literal[
    "ancestor_of_target",
    "direct_parent_of_target",
    "peer",
    "primary",
    "break_glass",
]

# ---------------------------------------------------------------------------
# Capability variants — sealed at a2; Phase F extends per-variant details
# ---------------------------------------------------------------------------


class ToolsCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    type: Literal["tools"]
    details: dict[str, Any] = Field(default_factory=dict)


class ResourcesCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    type: Literal["resources"]
    details: dict[str, Any] = Field(default_factory=dict)


class EventsCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    type: Literal["events"]
    details: dict[str, Any] = Field(default_factory=dict)


class MiddlewareCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    type: Literal["middleware"]
    details: dict[str, Any] = Field(default_factory=dict)


class HookContributionsCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    type: Literal["hook_contributions"]
    details: dict[str, Any] = Field(default_factory=dict)


class SystemIntegrationCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    type: Literal["system_integration"]
    details: dict[str, Any] = Field(default_factory=dict)


Capability = Annotated[
    Union[
        ToolsCapability,
        ResourcesCapability,
        EventsCapability,
        MiddlewareCapability,
        HookContributionsCapability,
        SystemIntegrationCapability,
    ],
    Discriminator("type"),
]

# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------


class Dependencies(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    required: list[str] = Field(default_factory=list)
    optional: list[str] = Field(default_factory=list)


class Lifecycle(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    priority: int = Field(default=50, ge=0, le=100)
    spawning_timeout_seconds: int = Field(
        default=SPAWNING_TIMEOUT_DEFAULT_SECONDS,
        ge=SPAWNING_TIMEOUT_MIN_SECONDS,
        le=SPAWNING_TIMEOUT_MAX_SECONDS,
    )
    dependencies: Dependencies = Field(default_factory=Dependencies)


class Permissions(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    required_relationship: list[RelationshipKind]

    @field_validator("required_relationship")
    @classmethod
    def at_least_one(cls, v: list[RelationshipKind]) -> list[RelationshipKind]:
        if not v:
            raise ValueError("required_relationship must have at least one entry")
        return v


class PluginInfo(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,63}$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+(?:[-+].+)?$")
    entrypoint: list[str] = Field(min_length=1)
    description: str | None = None
    env: dict[str, str] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Top-level manifest
# ---------------------------------------------------------------------------


class PluginManifest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    plugin: PluginInfo
    lifecycle: Lifecycle = Field(default_factory=Lifecycle)
    permissions: Permissions
    capabilities: list[Capability] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


def load_manifest(path: str | os.PathLike[str]) -> PluginManifest:
    """Read TOML at `path`, validate, return PluginManifest. Raises
    pydantic.ValidationError on schema violations (let it propagate)."""
    with open(path, "rb") as fh:
        data = tomllib.load(fh)
    return PluginManifest.model_validate(data)


def dump_manifest(manifest: PluginManifest, path: str | os.PathLike[str]) -> None:
    """Serialize `manifest` to TOML via tomli-w and write atomically
    (temp file + rename).

    `exclude_none=True` drops None-valued fields (e.g., PluginInfo.description
    when absent in the source manifest) since tomli_w cannot serialize NoneType.
    """
    data = manifest.model_dump(mode="python", exclude_none=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "wb") as fh:
        tomli_w.dump(data, fh)
    os.replace(tmp, path)
