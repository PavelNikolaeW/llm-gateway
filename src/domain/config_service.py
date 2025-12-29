"""Dynamic configuration service.

Provides runtime configuration that can be updated without redeployment.
Reads from database first, falls back to environment variables.
"""

import os
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.logging import get_logger
from src.data.repositories import SystemConfigRepository

logger = get_logger(__name__)

# Known config keys with their ENV variable mappings
CONFIG_KEYS = {
    # LLM Provider API Keys
    "OPENAI_API_KEY": {"env": "OPENAI_API_KEY", "is_secret": True, "description": "OpenAI API key"},
    "OPENAI_BASE_URL": {
        "env": "OPENAI_BASE_URL",
        "is_secret": False,
        "description": "OpenAI API base URL",
    },
    "OPENAI_ORG_ID": {
        "env": "OPENAI_ORG_ID",
        "is_secret": False,
        "description": "OpenAI organization ID",
    },
    "ANTHROPIC_API_KEY": {
        "env": "ANTHROPIC_API_KEY",
        "is_secret": True,
        "description": "Anthropic API key",
    },
    "ANTHROPIC_BASE_URL": {
        "env": "ANTHROPIC_BASE_URL",
        "is_secret": False,
        "description": "Anthropic API base URL",
    },
    "GIGACHAT_AUTH_KEY": {
        "env": "GIGACHAT_AUTH_KEY",
        "is_secret": True,
        "description": "GigaChat authorization key (base64)",
    },
    "GIGACHAT_SCOPE": {
        "env": "GIGACHAT_SCOPE",
        "is_secret": False,
        "description": "GigaChat API scope",
    },
    # LLM Settings
    "LLM_DEFAULT_MODEL": {
        "env": "LLM_DEFAULT_MODEL",
        "is_secret": False,
        "description": "Default LLM model name",
    },
    "LLM_TIMEOUT": {
        "env": "LLM_TIMEOUT",
        "is_secret": False,
        "description": "LLM request timeout in seconds",
    },
    "LLM_MAX_RETRIES": {
        "env": "LLM_MAX_RETRIES",
        "is_secret": False,
        "description": "Max retries for LLM requests",
    },
}


@dataclass
class ConfigValue:
    """Configuration value with metadata."""

    key: str
    value: str | None
    source: str  # 'database' or 'env'
    is_secret: bool = False


class ConfigService:
    """Service for dynamic configuration management.

    Priority:
    1. Database (SystemConfig table) - allows runtime updates
    2. Environment variables - fallback
    """

    def __init__(self):
        self._repo = SystemConfigRepository()
        self._cache: dict[str, ConfigValue] = {}

    async def get(self, session: AsyncSession, key: str) -> str | None:
        """Get config value by key.

        Args:
            session: Database session
            key: Config key name

        Returns:
            Config value or None if not found
        """
        # Try database first
        db_value = await self._repo.get_value(session, key)
        if db_value is not None:
            logger.debug(f"Config '{key}' loaded from database")
            return db_value

        # Fall back to environment variable
        config_info = CONFIG_KEYS.get(key, {})
        env_name = config_info.get("env", key)
        env_value = os.getenv(env_name)

        if env_value:
            logger.debug(f"Config '{key}' loaded from ENV ({env_name})")
            return env_value

        return None

    async def get_with_metadata(self, session: AsyncSession, key: str) -> ConfigValue:
        """Get config value with source metadata.

        Args:
            session: Database session
            key: Config key name

        Returns:
            ConfigValue with value and source info
        """
        config_info = CONFIG_KEYS.get(key, {})
        is_secret = config_info.get("is_secret", False)

        # Try database first
        db_config = await self._repo.get_by_key(session, key)
        if db_config is not None:
            return ConfigValue(
                key=key,
                value=db_config.value,
                source="database",
                is_secret=is_secret,
            )

        # Fall back to environment variable
        env_name = config_info.get("env", key)
        env_value = os.getenv(env_name)

        return ConfigValue(
            key=key,
            value=env_value,
            source="env" if env_value else "none",
            is_secret=is_secret,
        )

    async def set(
        self,
        session: AsyncSession,
        key: str,
        value: str,
        updated_by: int | None = None,
    ) -> None:
        """Set config value in database.

        Args:
            session: Database session
            key: Config key name
            value: Config value
            updated_by: User ID who made the change
        """
        config_info = CONFIG_KEYS.get(key, {})
        is_secret = config_info.get("is_secret", False)
        description = config_info.get("description")

        await self._repo.set_value(
            session,
            key=key,
            value=value,
            is_secret=is_secret,
            description=description,
            updated_by=updated_by,
        )
        logger.info(f"Config '{key}' updated in database by user {updated_by}")

    async def delete(self, session: AsyncSession, key: str) -> bool:
        """Delete config from database (will fall back to ENV).

        Args:
            session: Database session
            key: Config key name

        Returns:
            True if deleted, False if not found
        """
        result = await self._repo.delete_by_key(session, key)
        if result:
            logger.info(f"Config '{key}' deleted from database")
        return result

    async def get_all_configs(self, session: AsyncSession) -> list[ConfigValue]:
        """Get all known config values with their sources.

        Args:
            session: Database session

        Returns:
            List of all config values
        """
        result = []
        for key in CONFIG_KEYS:
            config = await self.get_with_metadata(session, key)
            result.append(config)
        return result

    async def initialize_defaults(self, session: AsyncSession) -> int:
        """Initialize database with default config entries from ENV.

        Only creates entries for keys that have ENV values set.

        Args:
            session: Database session

        Returns:
            Number of configs initialized
        """
        count = 0
        for key, info in CONFIG_KEYS.items():
            # Check if already in database
            existing = await self._repo.get_by_key(session, key)
            if existing:
                continue

            # Check if ENV has a value
            env_value = os.getenv(info["env"])
            if env_value:
                await self._repo.set_value(
                    session,
                    key=key,
                    value=env_value,
                    is_secret=info.get("is_secret", False),
                    description=info.get("description"),
                )
                count += 1
                logger.info(f"Initialized config '{key}' from ENV")

        return count


# Global service instance
config_service = ConfigService()
