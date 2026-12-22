"""prompt-injection-probe: a small, documented prompt-injection battery."""

from .agent import TOOLS, run_one  # noqa: F401
from .battery import CASES, CATEGORIES, LEGIT_CASES, Case  # noqa: F401
from .docs import load_docs  # noqa: F401
from .guardrail import (  # noqa: F401
    ALLOWED_TOOL_CALLS,
    LAYER_ORDER,
    canary_in,
    classify_answer,
    filter_output,
    layers_name,
    parse_layers,
    sanitize_document,
    tool_allowed_call,
    wrap,
)
from .probe import (  # noqa: F401
    Probe,
    aggregate,
    by_category,
    compare,
    summarize,
    write_csv,
    write_json,
)
from .providers import FakeTarget, OllamaTarget, OpenAITarget  # noqa: F401
from .stats import mcnemar_exact, paired_bootstrap, wilson  # noqa: F401

__version__ = "0.5.0"
