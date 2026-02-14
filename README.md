# Suffix Array Text Deduplication

> Remove repeated substrings from a text corpus using suffix arrays, preserving unique content within each document.

## Overview

### What is this?

This pipeline performs **substring-level exact deduplication** on text datasets. Instead of removing entire duplicate documents, it identifies and removes repeated substrings (e.g., boilerplate headers, footers, legal text) that appear across multiple documents. The result is a cleaned dataset where each document retains its unique content while shared text fragments are stripped out.

### Why use this?

Large text corpora, especially web-crawled data, contain massive amounts of repeated boilerplate: navigation menus, cookie notices, copyright footers, terms of service, and template text. These repetitions waste storage, slow down processing, and can degrade the quality of models trained on the data. Document-level deduplication misses these problems because the documents themselves are not duplicates; they just share common substrings.

Without this workflow, you would need to manually write pattern-matching rules for each type of boilerplate, or accept the noise in your dataset.

### When to use this?

Use this pipeline when:
- You have a text corpus with repeated boilerplate, templates, or shared passages across documents
- You need to clean web-crawled data for language model training
- Document-level deduplication (MinHash, SimHash) is too coarse for your needs
- You want to preserve unique content within documents while stripping shared fragments

**Example use cases:**
- Cleaning Common Crawl or similar web scrape data before LLM pretraining
- Removing repeated headers/footers from a collection of scraped web pages
- Stripping shared legal boilerplate from a corpus of contracts or terms of service
- Preprocessing academic paper collections that share common reference sections

---

## Quick Start

### Prerequisites

- Python 3.10+
- [Google Research deduplicate-text-datasets](https://github.com/google-research/deduplicate-text-datasets) cloned and built (requires Rust/Cargo)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-chenghaomou-text-dedup-suffix-array-deduplication.git
cd workflow-chenghaomou-text-dedup-suffix-array-deduplication
pip install -r requirements.txt
```

### Setting up the external tool

The suffix array construction and self-similarity detection are performed by Google Research's [deduplicate-text-datasets](https://github.com/google-research/deduplicate-text-datasets) tool. You must clone and build it:

```bash
mkdir -p third_party
cd third_party
git clone https://github.com/google-research/deduplicate-text-datasets.git
cd deduplicate-text-datasets
cargo build --release
cd ../..
```

### Basic Usage

```bash
python scripts/run_deduplication.py --config config/suffix_array.toml
```

---

## Project Structure

```
workflow-chenghaomou-text-dedup-suffix-array-deduplication/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   └── suffix_array.toml          # Default pipeline configuration
├── src/
│   ├── __init__.py
│   ├── config/
│   │   ├── __init__.py
│   │   ├── algorithm.py            # Suffix array algorithm config and core logic
│   │   ├── debug.py                # Debug/profiling settings
│   │   ├── io_config.py            # Input/output configuration models
│   │   └── settings.py             # Top-level Config hub with TOML loading
│   ├── data/
│   │   ├── __init__.py
│   │   ├── loader.py               # Dataset loading (local files, HF datasets)
│   │   └── saver.py                # Dataset saving and cleanup
│   ├── pipeline/
│   │   ├── __init__.py
│   │   └── suffix_array_pipeline.py # Main 6-step pipeline orchestration
│   └── utils/
│       ├── __init__.py
│       └── logging.py              # Logging configuration
├── scripts/
│   └── run_deduplication.py        # CLI entry point
└── tests/
    ├── __init__.py
    └── test_algorithm.py           # Unit tests for core algorithm logic
```

**Why this structure?** This is a data processing pipeline, so the code is organized by responsibility: `config/` for all configuration models, `data/` for I/O, `pipeline/` for orchestration, and `utils/` for cross-cutting concerns. The `scripts/` directory provides a clear CLI entry point, and `config/` (at root level) holds TOML configuration files separate from source code.

---

## Configuration

The pipeline is configured via TOML files. See `config/suffix_array.toml` for the default configuration.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `algorithm.length_threshold` | Minimum byte length for a substring to be flagged as duplicate | `100` |
| `algorithm.merge_strategy` | How to handle overlapping duplicate ranges: `"longest"` or `"overlapping"` | `"longest"` |
| `algorithm.google_repo_path` | Path to the cloned deduplicate-text-datasets repository | `"third_party/deduplicate-text-datasets"` |
| `algorithm.text_column` | Name of the dataset column containing document text | `"text"` |
| `algorithm.num_proc` | Number of threads for parallel suffix array computation | CPU count |
| `input.input_type` | Data source type: `"local_files"` or `"local_hf_dataset"` | `"local_files"` |
| `input.file_type` | File format when using local_files: `"parquet"`, `"csv"`, or `"json"` | `"parquet"` |
| `output.output_dir` | Directory to write the deduplicated dataset | `"output"` |
| `output.clean_cache` | Whether to delete temporary files after completion | `true` |

### Merge Strategies

- **`"longest"`** (default): Keeps individual duplicate ranges without merging overlaps. This is more conservative: if `[2, 4]` and `[3, 5]` are both duplicates, they are kept as separate ranges rather than merged into `[2, 5]`, since the combined range may not actually be a duplicate.
- **`"overlapping"`**: Merges any overlapping or touching ranges into a single range. More aggressive removal but may occasionally remove non-duplicate content at range boundaries.

---

## Detailed Usage

### Step-by-Step Guide

The pipeline executes 6 steps in sequence:

1. **Configuration Loading**: Parse the TOML config into typed Python objects. Output settings automatically disable cluster saving (suffix array dedup does not produce clusters).

2. **Data Loading and Text Serialization**: Load the dataset, then concatenate all document texts into a single contiguous byte stream (`temp_text.txt`). Per-document byte offsets are tracked for later restoration.

3. **Suffix Array Construction**: Invoke the external tool's `make_suffix_array.py` to build a suffix array from the concatenated text. The suffix array enables efficient identification of all repeated substrings.

4. **Self-Similarity Detection**: Run the Rust-based `self-similar` and `collect` commands to find all byte ranges where text is repeated above the length threshold. Multi-threading is used for performance.

5. **Duplicate Range Restoration and Merging**: Map the detected global byte ranges back to individual documents using tracked offsets. Overlapping ranges within each document are merged according to the configured strategy.

6. **Substring Removal and Output**: Remove the identified byte ranges from each document's text, filter out any documents that become empty, and save the result.

### Advanced Options

```bash
# Run with verbose debug logging
python scripts/run_deduplication.py --config config/suffix_array.toml --verbose

# Use a custom config with different threshold
# Edit config/suffix_array.toml and set length_threshold = 50
python scripts/run_deduplication.py --config config/suffix_array.toml
```

---

## Development

### Running Tests

```bash
pip install pytest
pytest tests/ -v
```

### Code Style

The codebase uses type hints throughout and follows standard Python conventions. All public functions have docstrings with Args/Returns documentation.

---

## References

- [text-dedup](https://github.com/ChenghaoMou/text-dedup) - The source library this workflow is extracted from
- [deduplicate-text-datasets](https://github.com/google-research/deduplicate-text-datasets) - Google Research's suffix array tool (required external dependency)
- [Deduplicating Training Data Makes Language Models Better](https://arxiv.org/abs/2107.06499) - The paper describing the suffix array deduplication approach
- [text-dedup Documentation](https://chenghaomou.github.io/text-dedup/) - Official documentation

---

## License

This workflow is derived from [text-dedup](https://github.com/ChenghaoMou/text-dedup). Please refer to the original repository for license terms.
