"""Tests for fingerprinting_log_record_utils.

Every test is deterministic: no clocks, no sleeps, no randomness.  The
fingerprints are compared against values derived from the same public helper
the implementation uses, and the awkward cases (non-string messages, matching
by logger name, repeated filtering) are covered explicitly.
"""

import logging
import unittest

from fingerprinting_log_record_utils import FingerprintFilter
from fingerprinting_log_record_utils.core import (
    FINGERPRINT_ATTRIBUTE,
    compute_fingerprint,
)


def make_record(
    level: int = logging.INFO,
    msg: object = "hello",
    args: tuple = (),
    name: str = "app",
) -> logging.LogRecord:
    """Build a LogRecord with no handler side effects.

    ``logging.LogRecord`` is constructed directly instead of going through a
    logger so the tests never touch global logging state and never emit
    output.
    """
    return logging.LogRecord(
        name=name,
        level=level,
        pathname=__file__,
        lineno=1,
        msg=msg,
        args=args,
        exc_info=None,
    )


class TestComputeFingerprint(unittest.TestCase):
    def test_deterministic(self) -> None:
        first = compute_fingerprint("INFO", "hello")
        second = compute_fingerprint("INFO", "hello")
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)

    def test_level_is_part_of_the_hash(self) -> None:
        self.assertNotEqual(
            compute_fingerprint("INFO", "hello"),
            compute_fingerprint("ERROR", "hello"),
        )

    def test_message_is_part_of_the_hash(self) -> None:
        self.assertNotEqual(
            compute_fingerprint("INFO", "hello"),
            compute_fingerprint("INFO", "world"),
        )

    def test_separator_disambiguates_boundaries(self) -> None:
        # Without a separator, ("INFO", "ab") and ("INF", "Oab") could collide.
        self.assertNotEqual(
            compute_fingerprint("INFO", "ab"),
            compute_fingerprint("INF", "Oab"),
        )


class TestFingerprintFilter(unittest.TestCase):
    def test_returns_true_and_attaches_fingerprint(self) -> None:
        record = make_record()
        result = FingerprintFilter().filter(record)
        self.assertTrue(result)
        self.assertEqual(
            getattr(record, FINGERPRINT_ATTRIBUTE),
            compute_fingerprint("INFO", "hello"),
        )

    def test_does_not_suppress_records(self) -> None:
        # Even a record that would normally be dropped by level checks must
        # pass through unchanged in terms of return value.
        record = make_record(level=logging.DEBUG)
        self.assertTrue(FingerprintFilter().filter(record))

    def test_lazy_args_are_resolved_before_hashing(self) -> None:
        record = make_record(msg="value=%s", args=("x",))
        FingerprintFilter().filter(record)
        self.assertEqual(
            getattr(record, FINGERPRINT_ATTRIBUTE),
            compute_fingerprint("INFO", "value=x"),
        )

    def test_non_string_message_is_normalised(self) -> None:
        # LogRecord.getMessage() returns the raw object when msg is not a
        # string and there are no args.  The filter must still attach a
        # fingerprint, and it must match the str() of that object.
        record = make_record(msg=1234)
        FingerprintFilter().filter(record)
        self.assertEqual(
            getattr(record, FINGERPRINT_ATTRIBUTE),
            compute_fingerprint("INFO", "1234"),
        )

    def test_different_levels_produce_different_fingerprints(self) -> None:
        info = make_record(level=logging.INFO, msg="same")
        error = make_record(level=logging.ERROR, msg="same")
        filter_ = FingerprintFilter()
        filter_.filter(info)
        filter_.filter(error)
        self.assertNotEqual(
            getattr(info, FINGERPRINT_ATTRIBUTE),
            getattr(error, FINGERPRINT_ATTRIBUTE),
        )

    def test_same_event_from_different_loggers_collapses(self) -> None:
        first = make_record(name="app.one")
        second = make_record(name="app.two")
        filter_ = FingerprintFilter()
        filter_.filter(first)
        filter_.filter(second)
        self.assertEqual(
            getattr(first, FINGERPRINT_ATTRIBUTE),
            getattr(second, FINGERPRINT_ATTRIBUTE),
        )

    def test_name_restriction_leaves_other_records_untouched(self) -> None:
        matching = make_record(name="app.sub")
        non_matching = make_record(name="other")
        filter_ = FingerprintFilter(name="app")
        self.assertTrue(filter_.filter(matching))
        self.assertTrue(filter_.filter(non_matching))
        self.assertTrue(hasattr(matching, FINGERPRINT_ATTRIBUTE))
        self.assertFalse(hasattr(non_matching, FINGERPRINT_ATTRIBUTE))

    def test_empty_name_matches_everything(self) -> None:
        record = make_record(name="anything")
        FingerprintFilter(name="").filter(record)
        self.assertTrue(hasattr(record, FINGERPRINT_ATTRIBUTE))

    def test_repeated_filtering_is_idempotent(self) -> None:
        record = make_record()
        filter_ = FingerprintFilter()
        filter_.filter(record)
        first = getattr(record, FINGERPRINT_ATTRIBUTE)
        filter_.filter(record)
        self.assertEqual(first, getattr(record, FINGERPRINT_ATTRIBUTE))


if __name__ == "__main__":
    unittest.main()
