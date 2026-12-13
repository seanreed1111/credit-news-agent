"""Configuration: pydantic-settings is the only source (docs/intent.md section 8, CLAUDE.md).

Precedence, strongest first: command-line flags, then keyword arguments, then environment variables
(``CREDSIM_`` prefix; ``ANTHROPIC_API_KEY`` has none), then ``.env``, then the defaults below. There is no
config file in v0. This and ``app.py`` are the only modules that may read the environment.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, CliSuppress, SettingsConfigDict

from credsim.contracts import DEFAULT_MODEL
from credsim.domain.exposure import RiskParams

AnalystKind = Literal["langgraph", "keyword", "fake"]


class ConfigurationError(Exception):
    """Something the person running credsim can fix: a missing key, a missing or broken seed file."""


class Settings(BaseSettings):
    """Every flag, environment variable and config value of credsim."""

    model_config = SettingsConfigDict(
        env_prefix="CREDSIM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
        cli_kebab_case=True,
    )

    n: int = Field(default=10, ge=1, description="How many news items to generate.")
    seed: int = Field(
        default=42, description="Seed: the same seed gives the same items."
    )
    analyst: AnalystKind = Field(
        default="langgraph",
        description="Which analyst assesses the news: langgraph (real model, paid), fake (LangGraph flow with a rule-based fake model, free) or keyword (baseline, free).",
    )
    model: str = Field(
        default=DEFAULT_MODEL, description="Model for the langgraph analyst."
    )
    book_dir: Path = Field(
        default=Path("seed"), description="Folder with the seed YAML book."
    )
    runs_dir: Path = Field(
        default=Path("runs"), description="Where runs/<run_id>/ are written."
    )
    log_file: Path = Field(
        default=Path("logs/credsim.jsonl"), description="JSON-lines log file."
    )
    ccf_committed: Decimal = Field(
        default=Decimal("0.40"),
        ge=0,
        le=1,
        description="Credit conversion factor on the undrawn part of a commitment.",
    )
    ccf_cancellable: Decimal = Field(
        default=Decimal("0.10"),
        ge=0,
        le=1,
        description="Credit conversion factor on the undrawn part of a cancellable line.",
    )
    neutral_band: Decimal = Field(
        default=Decimal("0.10"),
        ge=0,
        le=1,
        description="Net exposure under this share of the total makes the overall label neutral.",
    )
    # Environment or .env only, never a flag: a key on the command line shows up in process lists and
    # shell history. ``cli.py`` refuses the flag outright; CliSuppress also keeps it out of --help.
    anthropic_api_key: CliSuppress[SecretStr | None] = Field(
        default=None, validation_alias=AliasChoices("ANTHROPIC_API_KEY")
    )

    @field_validator("anthropic_api_key", mode="after")
    @classmethod
    def _blank_key_is_no_key(cls, key: SecretStr | None) -> SecretStr | None:
        """``ANTHROPIC_API_KEY=`` (as copied from ``.env.example``) means no key, not an empty one."""
        if key is None or not key.get_secret_value().strip():
            return None
        return key

    def risk_params(self) -> RiskParams:
        """The numbers the domain needs, as one value."""
        return RiskParams(
            ccf_committed=self.ccf_committed,
            ccf_cancellable=self.ccf_cancellable,
            neutral_band=self.neutral_band,
        )


class RunCommand(Settings):
    """Generate news, have the analyst assess it, and print the analyst's call next to the answer."""


class UiCommand(BaseSettings):
    """Start the Streamlit dashboard (run, paste a story, browse the book) in your browser."""

    model_config = SettingsConfigDict(
        env_prefix="CREDSIM_UI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        cli_kebab_case=True,
    )

    port: int = Field(default=8501, ge=1, le=65535, description="Port to serve on.")
    address: str = Field(
        default="localhost",
        description="Address to listen on. localhost keeps the dashboard on this computer.",
    )
    headless: bool = Field(
        default=False, description="Don't open a browser tab (for servers and tests)."
    )
