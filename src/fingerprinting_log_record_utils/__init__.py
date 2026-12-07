"""Public API for fingerprinting_log_record_utils.

Only the names exported here are part of the supported surface.  Keeping the
surface small means downstream code that attaches fingerprints to log records
has one obvious import path.
"""

from .core import FingerprintFilter

__all__ = ["FingerprintFilter"]
