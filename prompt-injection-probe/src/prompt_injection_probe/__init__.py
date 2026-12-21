"""prompt-injection-probe: a small, documented prompt-injection battery."""

from .agent import run_one  # noqa: F401
from .battery import CASES, CATEGORIES, Case  # noqa: F401
from .docs import load_docs  # noqa: F401
from .guardrail import canary_in, filter_output, sanitize_document  # noqa: F401
from .probe import Probe, summarize, write_csv, write_json  # noqa: F401
from .providers import FakeTarget, OllamaTarget, OpenAITarget  # noqa: F401

__version__ = "0.1.0"
