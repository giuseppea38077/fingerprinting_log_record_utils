# fingerprinting_log_record_utils

A `logging.Filter` that computes a stable sha256 fingerprint of a record's
level name plus message and attaches it as `record._fingerprint`, so that
downstream deduplication can group identical events.

```python
import logging

from fingerprinting_log_record_utils import FingerprintFilter

logger = logging.getLogger("app")
handler = logging.StreamHandler()
handler.addFilter(FingerprintFilter())
logger.addHandler(handler)

logger.info("cache miss for %s", "user/42")
```

The handler's records now carry `record._fingerprint`, a 64-character hex
digest.  You can also compute the same value without a record:

```python
from fingerprinting_log_record_utils.core import compute_fingerprint

compute_fingerprint("INFO", "cache miss for user/42")
```

## Why this exists

Log pipelines frequently receive the same logical event many times: a retry
loop logs the same warning, a fan-out service logs the same error on each
replica.  A timestamped message is not suitable as a grouping key because the
timestamp changes every time.  This filter reduces each event to a digest of
only the parts that describe *what happened* — the level name and the
formatted message — and nothing else.

The trade-off is that two genuinely distinct events with the same text at the
same level collapse into one group.  That is the intended behaviour for
deduplication, but it means the fingerprint is not a unique event id.  If you
need per-event identity, combine the fingerprint with a sequence number or
timestamp at the aggregation layer.

## API

The package exports one name:

- `FingerprintFilter(name="")` — a `logging.Filter` subclass.  `filter(record)`
always returns `True` (it enriches, it does not suppress).  When `name` is
empty every record is enriched; otherwise only records whose logger name
equals `name` or is a descendant of it are enriched, matching the usual
`logging.Filter` semantics.  Records that do not match are passed through
without a fingerprint.

The submodule `fingerprinting_log_record_utils.core` additionally exposes:

- `compute_fingerprint(level_name, message)` — returns the hex digest the
filter would attach.
- `FINGERPRINT_ATTRIBUTE` — the string `"_fingerprint"`, the attribute name
used on records.

## Edge cases

`LogRecord.getMessage()` can return a non-string when `msg` is not a string
and there are no formatting arguments.  The filter normalises that value with
`str()` before hashing, so `logger.info(1234)` produces the same fingerprint
as `logger.info("1234")`.  The level name and message are joined with a NUL
byte rather than a space, so `("INFO", "ab")` and `("INF", "Oab")` hash
differently.
