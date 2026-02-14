"""Suffix array algorithm configuration and core logic.

This module contains the SuffixArrayAlgorithmConfig class which encapsulates:
- Algorithm parameters (length threshold, merge strategy, external tool paths)
- Interval merging logic for overlapping duplicate byte ranges
- Byte-range restoration from global offsets to per-document offsets
- Subprocess execution for external suffix array tools
- Text cleanup to remove identified duplicate substrings
"""

import os
import subprocess
from collections import deque
from collections.abc import Generator
from pathlib import Path, PosixPath
from typing import Any, Literal

import numpy as np
from pydantic_settings import BaseSettings


class SuffixArrayAlgorithmConfig(BaseSettings):
    """Configuration for the suffix array deduplication algorithm.

    This algorithm delegates suffix array construction and self-similarity
    detection to Google Research's deduplicate-text-datasets tool, then
    handles byte-range restoration, merging, and substring removal.

    Attributes:
        algorithm_name: Fixed identifier for this algorithm type.
        text_column: Name of the column containing document text.
        index_column: Optional name of an existing index column.
        cluster_column: Name for the cluster assignment column (unused for suffix array).
        seed: Random seed for reproducibility.
        num_proc: Number of parallel processes/threads.
        batch_size: Batch size for dataset operations.
        merge_strategy: How to handle overlapping duplicate ranges.
            "longest" keeps individual ranges without merging overlaps.
            "overlapping" merges any overlapping ranges into one.
        length_threshold: Minimum byte length for a substring to be considered duplicate.
        google_repo_path: Path to the cloned deduplicate-text-datasets repository.
        cache_dir: Directory for intermediate suffix array data.
    """

    algorithm_name: Literal["suffix_array"] = "suffix_array"
    text_column: str = "text"
    index_column: str | None = None
    cluster_column: str = "__CLUSTER__"
    signature_column: str = "__SIGNATURE__"
    seed: int = 42
    num_proc: int = max(1, os.cpu_count() or 1)
    batch_size: int = 1000
    _rng: np.random.RandomState | None = None
    _internal_index_column: str = "__INDEX__"

    merge_strategy: Literal["longest", "overlapping"] = "longest"
    length_threshold: int = 100
    google_repo_path: str = "third_party/deduplicate-text-datasets"
    cache_dir: str = ".cache"

    def model_post_init(self, context: Any) -> None:
        if self._rng is not None:
            return
        self._rng = np.random.RandomState(self.seed)

    @property
    def internal_index_column(self) -> str:
        return self._internal_index_column

    @internal_index_column.setter
    def internal_index_column(self, value: str) -> None:
        self._internal_index_column = value

    @staticmethod
    def merge_intervals(
        intervals: list[slice],
        merge_strategy: Literal["longest", "overlapping"] = "longest",
    ) -> list[slice]:
        """Merge overlapping intervals according to the specified strategy.

        Args:
            intervals: List of slice objects representing byte ranges.
            merge_strategy: Strategy for merging.
                "overlapping" merges any ranges that overlap or touch.
                "longest" keeps individual ranges, only removing strict substrings.

        Returns:
            Merged list of slice objects.

        Examples:
            >>> SuffixArrayAlgorithmConfig.merge_intervals(
            ...     [slice(0, 10), slice(5, 15)], "overlapping"
            ... )
            [slice(0, 15, None)]
            >>> SuffixArrayAlgorithmConfig.merge_intervals(
            ...     [slice(0, 10), slice(5, 15)], "longest"
            ... )
            [slice(0, 10, None), slice(5, 15, None)]
        """
        if len(intervals) == 0:
            return []

        q = deque(
            sorted(
                (slice(s[0], s[1]) for s in {(s.start, s.stop) for s in intervals}),
                key=lambda x: (x.start, -x.stop),
            )
        )

        merged: list[slice] = []

        while q:
            current = q.popleft()

            if not merged:
                merged.append(current)
                continue

            prev = merged[-1]
            if merge_strategy == "overlapping":
                if prev.stop >= current.start:
                    merged[-1] = slice(prev.start, max(prev.stop, current.stop))
                else:
                    merged.append(current)
            elif merge_strategy == "longest":
                if current.stop <= prev.stop:
                    continue
                else:
                    merged.append(current)

        return merged

    @staticmethod
    def restore(
        boundaries: list[slice],
        segments: str | Path | list[slice],
    ) -> Generator[tuple[int, slice], None, None]:
        """Restore duplicate byte ranges to per-document local offsets.

        Maps global byte ranges (from the concatenated text file) back to
        individual document boundaries, splitting ranges that span documents.

        Args:
            boundaries: Per-document byte offset slices in the concatenated file.
            segments: Path to the output file containing duplicate ranges, or a
                list of slice objects for testing.

        Yields:
            Tuples of (document_index, local_byte_slice) for each duplicate range
            mapped to a specific document.
        """
        indices: deque[slice] = deque([])

        if isinstance(segments, (str, PosixPath)):
            with open(segments) as f:
                for line in f:
                    try:
                        left, right = line.strip().split(" ", 1)
                        if left.isdigit() and right.isdigit():
                            indices.append(slice(int(left), int(right)))
                    except ValueError:
                        continue
        elif isinstance(segments, list):
            indices = deque(segments)

        for i, s in enumerate(boundaries):
            while indices:
                curr_slice = indices.popleft()
                while curr_slice.stop <= s.start and indices:
                    curr_slice = indices.popleft()

                x, y = curr_slice.start, curr_slice.stop
                if y <= s.start:
                    break

                if x >= s.stop:
                    indices.appendleft(slice(x, y))
                    break

                if s.start <= x < s.stop <= y:
                    yield i, slice(x - s.start, s.stop - s.start)
                    if y > s.stop:
                        indices.appendleft(slice(s.stop, y))
                    break
                elif s.start <= x < y <= s.stop:
                    yield i, slice(x - s.start, y - s.start)
                    continue
                elif x < s.start < y <= s.stop:
                    yield i, slice(0, y - s.start)
                    continue
                elif x < s.start < s.stop <= y:
                    yield i, slice(0, s.stop - s.start)
                    if y > s.stop:
                        indices.appendleft(slice(s.stop, y))
                    break

    @staticmethod
    def restore_and_merge(
        boundaries: list[slice],
        segments: str | Path | list[slice],
        k: int,
        merge_strategy: Literal["longest", "overlapping"] = "longest",
    ) -> tuple[list[list[slice]], int]:
        """Restore duplicate ranges to document boundaries and merge them.

        Combines restore() and merge_intervals() to produce a per-document
        list of merged duplicate byte ranges ready for removal.

        Args:
            boundaries: Per-document byte offset slices.
            segments: Path to duplicate ranges file or list of slices.
            k: Minimum duplicate substring byte length to keep.
            merge_strategy: How to merge overlapping ranges.

        Returns:
            A tuple of (per_document_slices, total_duplicate_bytes) where
            per_document_slices[i] is the list of byte ranges to remove
            from document i.
        """
        duplicate_size = 0
        results: list[list[slice]] = [[] for _ in boundaries]
        for idx, s in SuffixArrayAlgorithmConfig.restore(boundaries, segments):
            if s.stop - s.start >= k:
                results[int(idx)].append(s)
        for i, _ in enumerate(results):
            results[i] = SuffixArrayAlgorithmConfig.merge_intervals(results[i], merge_strategy)
            duplicate_size += sum([s.stop - s.start for s in results[i]])
        return results, duplicate_size

    def run_command(self, cmd: str, cwd: str) -> None:
        """Execute an external shell command.

        Used to invoke the Google Research deduplicate-text-datasets tools
        (Python suffix array builder and Rust self-similarity detector).

        Args:
            cmd: The shell command string to execute.
            cwd: Working directory for the command.

        Raises:
            RuntimeError: If the command exits with a non-zero return code.
        """
        p = subprocess.Popen(
            cmd,
            shell=True,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stdout, stderr = p.communicate()
        if p.returncode != 0:
            error_msg = f"Command {cmd} failed with code {p.returncode}. CWD: {cwd}"
            if stdout:
                error_msg += f"\nstdout:\n{stdout.decode(errors='replace')}"
            if stderr:
                error_msg += f"\nstderr:\n{stderr.decode(errors='replace')}"
            raise RuntimeError(error_msg)

    @staticmethod
    def clean_up(text: str, slices: list[slice]) -> str:
        """Remove duplicate substrings from text by excising byte ranges.

        Args:
            text: The original document text.
            slices: List of byte-offset slices to remove from the text.

        Returns:
            The text with the specified byte ranges removed.

        Examples:
            >>> SuffixArrayAlgorithmConfig.clean_up(
            ...     "This is a test.", [slice(0, 4), slice(5, 7)]
            ... )
            '  a test.'
        """
        byte_array = bytearray(text, "utf-8")
        result = bytearray()
        start = 0
        for s in slices:
            result.extend(byte_array[start : s.start])
            start = s.stop
        result.extend(byte_array[start:])

        return result.decode("utf-8", errors="ignore")
