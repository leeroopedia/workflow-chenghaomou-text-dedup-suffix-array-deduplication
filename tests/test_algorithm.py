"""Tests for the suffix array algorithm configuration and core logic."""

import pytest

from src.config.algorithm import SuffixArrayAlgorithmConfig


class TestMergeIntervals:
    """Tests for the merge_intervals static method."""

    def test_empty_intervals(self) -> None:
        result = SuffixArrayAlgorithmConfig.merge_intervals([])
        assert result == []

    def test_single_interval(self) -> None:
        result = SuffixArrayAlgorithmConfig.merge_intervals([slice(0, 10)])
        assert result == [slice(0, 10)]

    def test_overlapping_merge_strategy(self) -> None:
        intervals = [slice(0, 10), slice(5, 15), slice(20, 30)]
        result = SuffixArrayAlgorithmConfig.merge_intervals(intervals, "overlapping")
        assert result == [slice(0, 15), slice(20, 30)]

    def test_longest_merge_strategy(self) -> None:
        intervals = [slice(0, 10), slice(5, 15), slice(20, 30)]
        result = SuffixArrayAlgorithmConfig.merge_intervals(intervals, "longest")
        assert result == [slice(0, 10), slice(5, 15), slice(20, 30)]

    def test_longest_removes_substrings(self) -> None:
        intervals = [slice(0, 10), slice(2, 8)]
        result = SuffixArrayAlgorithmConfig.merge_intervals(intervals, "longest")
        assert result == [slice(0, 10)]

    def test_touching_intervals_overlapping(self) -> None:
        intervals = [slice(0, 5), slice(5, 10)]
        result = SuffixArrayAlgorithmConfig.merge_intervals(intervals, "overlapping")
        assert result == [slice(0, 10)]

    def test_duplicate_intervals(self) -> None:
        intervals = [slice(0, 10)] * 5
        result = SuffixArrayAlgorithmConfig.merge_intervals(intervals)
        assert result == [slice(0, 10)]


class TestRestore:
    """Tests for the restore static method."""

    def test_basic_restore(self) -> None:
        boundaries = [slice(0, 10), slice(10, 20)]
        segments = [slice(0, 5), slice(12, 19)]
        result = list(SuffixArrayAlgorithmConfig.restore(boundaries, segments))
        assert (0, slice(0, 5)) in result
        assert (1, slice(2, 9)) in result

    def test_cross_boundary_segment(self) -> None:
        boundaries = [slice(0, 10), slice(10, 20)]
        segments = [slice(5, 15)]
        result = list(SuffixArrayAlgorithmConfig.restore(boundaries, segments))
        assert len(result) == 2


class TestRestoreAndMerge:
    """Tests for the restore_and_merge static method."""

    def test_basic_restore_and_merge(self) -> None:
        boundaries = [slice(0, 10), slice(10, 20)]
        segments = [slice(0, 5), slice(5, 10), slice(12, 19)]
        result, dup_size = SuffixArrayAlgorithmConfig.restore_and_merge(
            boundaries, segments, 5, "longest"
        )
        assert len(result) == 2
        assert dup_size == 17

    def test_filter_short_segments(self) -> None:
        boundaries = [slice(0, 100)]
        segments = [slice(0, 3)]  # below threshold of 5
        result, dup_size = SuffixArrayAlgorithmConfig.restore_and_merge(
            boundaries, segments, 5, "longest"
        )
        assert result == [[]]
        assert dup_size == 0


class TestCleanUp:
    """Tests for the clean_up static method."""

    def test_basic_cleanup(self) -> None:
        result = SuffixArrayAlgorithmConfig.clean_up(
            "This is a test.", [slice(0, 4), slice(5, 7)]
        )
        assert result == "  a test."

    def test_no_slices(self) -> None:
        result = SuffixArrayAlgorithmConfig.clean_up("Hello world", [])
        assert result == "Hello world"

    def test_full_removal(self) -> None:
        text = "abc"
        result = SuffixArrayAlgorithmConfig.clean_up(text, [slice(0, 3)])
        assert result == ""
