import os
import sys
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, ClassVar, Optional

import pandas as pd
from pydantic import field_validator

from remind_mfa.common.helpers import RemindMFABaseModel


def add_assumption_doc(
    type: str, name: str, description: str, value: str | None = None, source: str | None = None
):
    """Add an assumption to the list of assumptions.

    The assumption is stored for each model separately.

    Args:
        type (str): The type of the assumption. Must be one of the allowed types:
            "ad-hoc fix", "model assumption", "integer number", "expert guess", "literature value", "model switch".
        name (str): The name of the assumption. This should be a short, descriptive name.
        description (str): A thorough explanation of the assumption. Should be understandable for
            users of the model without knowledge of the code.
        value (str, optional): The value of the assumption, if applicable. Defaults to None.
        source (str, optional): The source for literature data. Defaults to None.
    """
    caller = sys._getframe(1)
    assumption = Assumption(
        type=type,
        name=name,
        value=value,
        description=description,
        file=Path(caller.f_code.co_filename),
        line_number=caller.f_lineno,
        source=source,
    )
    log = _collecting_log.get()
    if log is None:
        raise RuntimeError(
            f"Assumption '{name}' is documented while no assumption log is collecting. Document "
            "assumptions during a model run, or within `AssumptionLog().collecting()`."
        )
    log.add(assumption)


class Assumption(RemindMFABaseModel):
    type: str
    name: str
    description: str
    file: Path
    line_number: int
    value: Optional[Any] = None
    source: Optional[str] = None
    _allowed_types: ClassVar = [
        "ad-hoc fix",
        "model assumption",
        "integer number",
        "expert guess",
        "literature value",
        "model switch",
    ]

    @field_validator("type", mode="after")
    @classmethod
    def check_type(cls, v):
        if v not in cls._allowed_types:
            raise ValueError("assumption type must be one of: " + str(cls._allowed_types))
        return v

    @property
    def file_relative(self) -> Path:
        return self.file.relative_to(os.path.abspath(os.curdir))

    def __str__(self):
        str_out = "Assumption:\n"
        str_out += f"  Type: {self.type}\n"
        str_out += f"  Name: {self.name}\n"
        if self.value is not None:
            str_out += f"  Value: {self.value}\n"
        str_out += f"  Description: {self.description}\n"
        if self.source is not None:
            str_out += f"  Source: {self.source}\n"
        str_out += f"  File: {self.file_relative.as_posix()}, Line: {self.line_number}"
        return str_out


class AssumptionLog:
    """A log of assumptions."""

    def __init__(self):
        self.assumptions: list[Assumption] = []

    def add(self, assumption: Assumption):
        """Record an assumption."""
        self.assumptions.append(assumption)

    @contextmanager
    def collecting(self) -> Generator[AssumptionLog]:
        """Record the assumptions documented within the context in this log."""
        token = _collecting_log.set(self)
        try:
            yield self
        finally:
            _collecting_log.reset(token)

    def __str__(self) -> str:
        return "\n".join(str(a) for a in self.assumptions)

    def to_df(self) -> pd.DataFrame:
        """Return the assumptions as a pandas DataFrame."""
        if not self.assumptions:
            return pd.DataFrame()
        records = [a.model_dump() | {"file": a.file_relative.as_posix()} for a in self.assumptions]
        # object dtype keeps missing values as None
        return pd.DataFrame(records, dtype=object)

    def to_markdown(self) -> str:
        """Return the assumptions as a markdown table."""
        return self.to_df().to_markdown(index=False)


_collecting_log: ContextVar[AssumptionLog | None] = ContextVar("collecting_log", default=None)
"""The assumption log that `add_assumption_doc` records into, set by `AssumptionLog.collecting`."""
