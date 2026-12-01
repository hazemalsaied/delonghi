"""Token counting for P7 (and later P9), with `tiktoken`'s `cl100k_base` encoding as
an approximation of the `strong` model's tokenizer (P7-05, ADR-029).

`cl100k_base` normally fetches its BPE ranks file over the network on first use; the
file is vendored at `data/tiktoken_cache/` (named by `tiktoken`'s own cache key, its
content verified by `tiktoken` against its expected hash) so this never happens, in
line with QA-06 (no network call outside a `@pytest.mark.live` test).
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(Path(__file__).parent / "data" / "tiktoken_cache"))

import tiktoken

_ENCODING = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """Approximate token count of `text` (P7-05)."""
    return len(_ENCODING.encode(text))
