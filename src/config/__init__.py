"""Configuration module for the suffix array deduplication pipeline."""

from src.config.settings import Config, load_config_from_toml
from src.config.algorithm import SuffixArrayAlgorithmConfig
from src.config.io_config import InputConfig, LocalInputConfig, LocalHFDatasetInputConfig, OutputConfig
from src.config.debug import DebugConfig

__all__ = [
    "Config",
    "DebugConfig",
    "InputConfig",
    "LocalHFDatasetInputConfig",
    "LocalInputConfig",
    "OutputConfig",
    "SuffixArrayAlgorithmConfig",
    "load_config_from_toml",
]
