"""A logging.Filter that attaches a stable fingerprint to each record.

The fingerprint is a hex digest of a canonical byte string built from the
record's level name and message.  It is deliberately *not* derived from the
record's timestamp, logger name, or any formatting-produced text, because the
whole point is that two events that say the same thing at the same severity
land on the same fingerprint even when they occurred at different times or
came from different loggers.

We use ``logging.LogRecord.getMessage()`` rather than ``record.msg`` so that
lazy ``%s``-style arguments are resolved before hashing, and we coerce the
result to ``str`` because ``getMessage()`` can return a non-string when the
format string is empty.  A digest is used instead of the raw canonical string
so that records stay small; ``sha256`` is chosen because it is in the standard
library, is collision-resistant, and is fast enough for a per-record filter.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Final

__all__ = ["FingerprintFilter"]

# The field name is a module-level constant so callers and tests can refer to
# it without copying a literal.  It is intentionally namespaced with an
# underscore prefix to make accidental collisions with application fields
# unlikely.
FINGERPRINT_ATTRIBUTE: Final[str] = "_fingerprint"

# Separator between the level name and the message.  A NUL byte cannot appear
# in a Python str that came from a log format string in practice, so it is a
# safe unambiguous delimiter: ("INFO", "a\x00b") and ("INFO\x00a", "b") hash
# differently, which a plain space would not guarantee.
_SEPARATOR: Final[str] = "\x00"


def _canonical_bytes(level_name: str, message: str) -> bytes:
    """Return the exact byte string that is hashed.

    Kept as a helper so the test suite can assert on the canonical form
    without re-deriving it, and so the separator choice is documented in one
    place.
    """
    return f"{level_name}{_SEPARATOR}{message}".encode("utf-8", errors="surrogatepass")


def compute_fingerprint(level_name: str, message: str) -> str:
    """Return the hex sha256 fingerprint for a level name and message.

    This is a plain function rather than a method so that callers who already
    have a level and message (for example, a metrics pipeline) can compute the
    same value the filter would attach.
    """
    return hashlib.sha256(_canonical_bytes(level_name, message)).hexdigest()


class FingerprintFilter(logging.Filter):
    """Attach a stable fingerprint to every record that passes through.

    The filter always returns ``True``: its job is enrichment, not filtering.
    Downstream handlers can then read ``record._fingerprint`` to group
    identical events.  The attribute name is exposed as
    :data:`FINGERPRINT_ATTRIBUTE`.

    ``name`` follows the usual ``logging.Filter`` semantics: an empty string
    accepts every record, otherwise only records whose logger name equals or
    is a descendant of ``name`` are enriched.  Records that do not match the
    name are passed through untouched and without a fingerprint.
    """

    def __init__(self, name: str = "") -> None:
        super().__init__(name)

    def filter(self, record: logging.LogRecord) -> bool:
        """Return ``True`` and set the fingerprint when the record matches.

        The return value is always ``True`` so this filter never suppresses a
        record; that is the documented contract of the class.  The fingerprint
        is only attached when :meth:`logging.Filter.filter` would accept the
        record, so a filter constructed with a logger name does not pollute
        unrelated records.
        """
        if super().filter(record):
            message = record.getMessage()
            if not isinstance(message, str):
                # getMessage() can return the raw object when msg is not a
                # string and there are no args; normalise so the hash is
                # stable across those cases.
                message = str(message)
            setattr(record, FINGERPRINT_ATTRIBUTE, compute_fingerprint(record.levelname, message))
        return True
