"""Top-level configuration hub with TOML loading support."""

from pathlib import Path
from typing import Any, override

from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from src.config.algorithm import SuffixArrayAlgorithmConfig
from src.config.debug import DebugConfig
from src.config.io_config import InputConfigType, OutputConfigType


class Config(BaseSettings):
    """Top-level configuration object for the suffix array deduplication pipeline.

    Loads settings from a TOML file and initializes all sub-configurations
    for input, algorithm, output, and debug settings. Automatically disables
    cluster saving for suffix array mode (since it does not produce clusters).

    Attributes:
        input: Input data source configuration.
        algorithm: Suffix array algorithm-specific settings.
        output: Output and saving behavior configuration.
        debug: Debug and profiling settings.
    """

    input: InputConfigType
    algorithm: SuffixArrayAlgorithmConfig
    output: OutputConfigType
    debug: DebugConfig

    model_config = SettingsConfigDict(toml_file="config.toml")

    @override
    def model_post_init(self, context: Any) -> None:
        super().model_post_init(context)
        if isinstance(self.algorithm, SuffixArrayAlgorithmConfig):
            self.output.save_clusters = False
            self.output.keep_cluster_column = False

    @classmethod
    @override
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (TomlConfigSettingsSource(settings_cls),)


def load_config_from_toml(toml_path: Path) -> Config:
    """Load a Config from a TOML file path.

    Args:
        toml_path: Path to the TOML configuration file.

    Returns:
        A fully initialized Config object.
    """
    original_config = Config.model_config.copy()
    Config.model_config = SettingsConfigDict(toml_file=str(toml_path))
    try:
        config = Config()  # type: ignore[call-arg]
    finally:
        Config.model_config = original_config
    return config
