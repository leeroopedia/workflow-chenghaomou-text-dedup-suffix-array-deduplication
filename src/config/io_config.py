"""Input and output configuration models."""

from typing import Any, Literal

from pydantic_settings import BaseSettings


class InputConfig(BaseSettings):
    """Base input configuration."""

    input_type: Literal["local_files", "local_hf_dataset"]


class LocalInputConfig(InputConfig):
    """Configuration for loading local files (parquet, csv, json)."""

    input_type: Literal["local_files"] = "local_files"  # type: ignore[assignment]
    file_type: Literal["parquet", "csv", "json"] = "parquet"
    read_arguments: dict[str, Any]


class LocalHFDatasetInputConfig(InputConfig):
    """Configuration for loading a local HuggingFace dataset from disk."""

    input_type: Literal["local_hf_dataset"] = "local_hf_dataset"  # type: ignore[assignment]
    read_arguments: dict[str, Any]


type InputConfigType = LocalInputConfig | LocalHFDatasetInputConfig


class OutputConfig(BaseSettings):
    """Output configuration for the deduplication pipeline."""

    output_dir: str
    skip_filtering: bool = False
    clean_cache: bool = False
    save_clusters: bool = False
    keep_index_column: bool = False
    keep_cluster_column: bool = False


type OutputConfigType = OutputConfig
