"""Configuration settings for Cognitive OS."""

import os
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # App settings
    app_name: str = "Cognitive OS"
    debug: bool = False
    
    # Database
    database_url: str = Field(
        default="sqlite:///./data/cognitive_os.db",
        description="SQLite database URL"
    )
    
    # Data directories
    data_dir: Path = Field(
        default=Path("./data"),
        description="Root directory for all data storage"
    )
    runs_dir: Path = Field(
        default=Path("./data/runs"),
        description="Directory for run artifacts"
    )
    
    # OpenAI
    openai_api_key: str = Field(
        default="",
        description="OpenAI API key"
    )
    openai_model: str = Field(
        default="gpt-5.2-thinking",
        description="Default OpenAI model to use (gpt-5.2-instant, gpt-5.2-thinking, gpt-5.2-pro)"
    )
    openai_temperature: float = Field(
        default=0.7,
        description="Default temperature for LLM calls"
    )
    
    # ChromaDB
    chroma_persist_dir: Path = Field(
        default=Path("./data/chroma"),
        description="Directory for ChromaDB persistence"
    )
    
    # API settings
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


def get_settings() -> Settings:
    """Get application settings singleton."""
    return Settings()


# Create directories on import
settings = get_settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.runs_dir.mkdir(parents=True, exist_ok=True)
settings.chroma_persist_dir.mkdir(parents=True, exist_ok=True)

