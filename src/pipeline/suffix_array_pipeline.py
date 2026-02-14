"""Main suffix array deduplication pipeline.

Orchestrates the complete 6-step workflow:
1. Configuration loading
2. Data loading and text serialization
3. Suffix array construction (external tool)
4. Self-similarity detection (external Rust tool)
5. Duplicate range restoration and merging
6. Substring removal and output
"""

import logging
import shutil
import time
from pathlib import Path

from datasets import Dataset

from src.config.algorithm import SuffixArrayAlgorithmConfig
from src.config.settings import Config
from src.data.loader import load_dataset
from src.data.saver import save_dataset

logger = logging.getLogger(__name__)


def _load_and_preprocess(config: Config) -> tuple[Dataset, int]:
    """Load the dataset and compute its byte size.

    Args:
        config: Pipeline configuration.

    Returns:
        Tuple of (dataset, original_size_bytes).
    """
    ds = load_dataset(config)
    original_size = ds.data.nbytes
    return ds, original_size


def _serialize_to_bytes(
    ds: Dataset,
    text_column: str,
    output_path: Path,
) -> list[slice]:
    """Serialize all document texts into a single contiguous byte stream.

    Concatenates all documents into one file for suffix array construction.
    Tracks per-document byte offsets for later restoration.

    Args:
        ds: The loaded dataset.
        text_column: Name of the column containing text.
        output_path: Path to write the concatenated byte file.

    Returns:
        List of byte-offset slices, one per document.
    """
    offsets: list[slice] = []
    start = 0
    with open(output_path, "wb") as f:
        for doc in ds:
            doc_bytes = doc[text_column].encode("utf-8")  # type: ignore[union-attr]
            end = start + len(doc_bytes)
            offsets.append(slice(start, end))
            start = end
            f.write(doc_bytes)

    logger.info(
        "Serialized %d documents into %d bytes at %s",
        len(offsets),
        start,
        output_path,
    )
    return offsets


def _build_suffix_array(
    algo: SuffixArrayAlgorithmConfig,
    temp_text: Path,
) -> None:
    """Invoke the external tool to build a suffix array.

    Args:
        algo: Algorithm configuration with external tool path.
        temp_text: Path to the concatenated text file.
    """
    logger.info("Building suffix array...")
    algo.run_command(
        f"python scripts/make_suffix_array.py {temp_text.relative_to(algo.google_repo_path)}",
        algo.google_repo_path,
    )
    logger.info("Suffix array construction complete")


def _detect_self_similarity(
    algo: SuffixArrayAlgorithmConfig,
    temp_text: Path,
    cache_dir: Path,
    temp_output: Path,
) -> None:
    """Run self-similarity detection and collection using the Rust tool.

    Executes two sub-commands:
    1. self-similar: identifies all repeated byte ranges above the length threshold
    2. collect: aggregates results into a final output file

    Args:
        algo: Algorithm configuration.
        temp_text: Path to the concatenated text file.
        cache_dir: Cache directory for intermediate suffix array data.
        temp_output: Path to write the duplicate ranges output.
    """
    logger.info("Running self-similarity detection...")
    algo.run_command(
        f"cargo run self-similar"
        f" --data-file {temp_text.relative_to(algo.google_repo_path)}"
        f" --length-threshold {algo.length_threshold}"
        f" --cache-dir {cache_dir.relative_to(algo.google_repo_path)}"
        f" --num-threads {algo.num_proc}",
        algo.google_repo_path,
    )

    logger.info("Collecting self-similarity results...")
    algo.run_command(
        f"cargo run collect"
        f" --data-file {temp_text.relative_to(algo.google_repo_path)}"
        f" --length-threshold {algo.length_threshold}"
        f" --cache-dir {cache_dir.relative_to(algo.google_repo_path)}"
        f" > {temp_output.relative_to(algo.google_repo_path)}",
        algo.google_repo_path,
    )
    logger.info("Self-similarity detection complete")


def _restore_and_merge(
    algo: SuffixArrayAlgorithmConfig,
    offsets: list[slice],
    temp_output: Path,
) -> tuple[list[list[slice]], int]:
    """Restore duplicate byte ranges to document boundaries and merge.

    Args:
        algo: Algorithm configuration.
        offsets: Per-document byte offset slices.
        temp_output: Path to the duplicate ranges file.

    Returns:
        Tuple of (per_document_slices, total_duplicate_bytes).
    """
    logger.info("Restoring and merging duplicate ranges...")
    duplicate_slices, duplicate_size = algo.restore_and_merge(
        offsets,
        temp_output,
        algo.length_threshold,
        algo.merge_strategy,
    )
    logger.info("Found %d duplicate bytes across all documents", duplicate_size)
    return duplicate_slices, duplicate_size


def _deduplicate(
    ds: Dataset,
    algo: SuffixArrayAlgorithmConfig,
    duplicate_slices: list[list[slice]],
) -> Dataset:
    """Remove duplicate substrings and filter empty documents.

    Args:
        ds: The dataset to deduplicate.
        algo: Algorithm configuration.
        duplicate_slices: Per-document list of byte ranges to remove.

    Returns:
        The deduplicated dataset with empty documents removed.
    """
    logger.info("Removing duplicate substrings from documents...")
    ds = ds.map(
        lambda content, idx: {
            algo.text_column: algo.clean_up(content, duplicate_slices[idx]),
        },
        with_indices=True,
        input_columns=[algo.text_column],
        desc="Deduplicating",
    ).filter(
        lambda content: len(content) > 0,
        input_columns=[algo.text_column],
        desc="Filtering empty documents",
    )
    return ds


def run_pipeline(config: Config) -> None:
    """Run the complete suffix array deduplication pipeline.

    Executes all 6 steps of the workflow:
    1. Load and preprocess data
    2. Serialize text to a contiguous byte stream
    3. Build suffix array using external tool
    4. Detect self-similar (duplicate) substrings
    5. Restore byte ranges to document boundaries and merge
    6. Remove duplicate substrings and save output

    Args:
        config: Fully initialized pipeline configuration.
    """
    algo = config.algorithm
    assert isinstance(algo, SuffixArrayAlgorithmConfig)

    cache_dir = Path(algo.google_repo_path) / algo.cache_dir
    temp_output_dir = Path(algo.google_repo_path) / "output"
    temp_dir = Path(algo.google_repo_path) / "tmp"
    temp_text = temp_output_dir / "temp_text.txt"
    temp_output = temp_output_dir / "temp_output.txt"

    # Clean and create temporary directories
    for d in {cache_dir, temp_output_dir, temp_dir}:
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(exist_ok=True, parents=True)

    total_start = time.perf_counter()

    # Step 1-2: Load and serialize
    step_start = time.perf_counter()
    ds, original_size = _load_and_preprocess(config)
    offsets = _serialize_to_bytes(ds, algo.text_column, temp_text)
    logger.info("Preprocessing: %.2f s", time.perf_counter() - step_start)

    # Step 3: Build suffix array
    step_start = time.perf_counter()
    _build_suffix_array(algo, temp_text)
    logger.info("Suffix array construction: %.2f s", time.perf_counter() - step_start)

    # Step 4: Self-similarity detection
    step_start = time.perf_counter()
    _detect_self_similarity(algo, temp_text, cache_dir, temp_output)
    logger.info("Self-similarity detection: %.2f s", time.perf_counter() - step_start)

    # Step 5: Restore and merge
    step_start = time.perf_counter()
    duplicate_slices, _ = _restore_and_merge(algo, offsets, temp_output)
    logger.info("Restore and merge: %.2f s", time.perf_counter() - step_start)

    # Step 6: Deduplicate and save
    step_start = time.perf_counter()
    ds = _deduplicate(ds, algo, duplicate_slices)
    save_dataset(config, final_data=ds, clusters={})
    logger.info("Deduplication and save: %.2f s", time.perf_counter() - step_start)

    # Cleanup
    if config.output.clean_cache:
        logger.info("Cleaning up temporary files...")
        ds.cleanup_cache_files()
        shutil.rmtree(temp_output_dir, ignore_errors=True)
        shutil.rmtree(temp_dir, ignore_errors=True)
        shutil.rmtree(cache_dir, ignore_errors=True)

    total_time = time.perf_counter() - total_start
    logger.info(
        "Pipeline complete in %.2f s. Before: %.2f MB, After: %.2f MB",
        total_time,
        original_size / 1024 / 1024,
        ds.data.nbytes / 1024 / 1024,
    )
