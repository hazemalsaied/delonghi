"""JSON artifacts read and written through `Storage` (STEP-02).

Output is deterministic: same data, same bytes (UTF-8, 2-space indent, final newline).
Pydantic models keep their field order; plain mappings are written with sorted keys.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, JsonValue

from delonghi.core.ports import Storage


def dumps_json(data: BaseModel | JsonValue) -> bytes:
    if isinstance(data, BaseModel):
        payload: Any = data.model_dump(mode="json")
        sort_keys = False
    else:
        payload, sort_keys = data, True
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=sort_keys) + "\n").encode()


def write_json(storage: Storage, path: str, data: BaseModel | JsonValue) -> None:
    storage.write(path, dumps_json(data))


def read_json(storage: Storage, path: str) -> Any:
    return json.loads(storage.read(path))


def read_model[M: BaseModel](storage: Storage, path: str, model: type[M]) -> M:
    return model.model_validate_json(storage.read(path))
