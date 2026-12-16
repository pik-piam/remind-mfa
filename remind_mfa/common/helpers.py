import logging
from datetime import datetime
from enum import Enum
from string import Template
from typing import TYPE_CHECKING, ClassVar
from pathlib import Path

import flodym as fd
from pydantic import BaseModel, ConfigDict

from remind_mfa.common.code_version import CodeVersion

if TYPE_CHECKING:
    from remind_mfa.common.common_model import CommonModel

_BATCH_EXPORT_PATH = None

DOCS_PATH = Path(__file__).parents[2] / "docs"


class ExportPrefixTemplate(Template):
    """Template of the export prefix.

    - `${date}`: the date and time of the export
    - `${version}`: the remind-mfa version
    - `${hash}`:  the abbreviated git commit (`unknown` if the code does not run from a git
    checkout).
    """

    PLACEHOLDERS: ClassVar[frozenset[str]] = frozenset({"date", "version", "hash"})
    DATE_FORMAT: ClassVar[str] = "%Y-%m-%d--%H-%M-%S"

    def check(self):
        """Reject malformed and unknown placeholders, before a model runs into them at export."""
        unknown = set(self.get_identifiers()) - self.PLACEHOLDERS
        if not self.is_valid() or unknown:
            raise ValueError(
                f"Export prefix '{self.template}' may only contain the placeholders "
                f"{', '.join(f'${{{name}}}' for name in sorted(self.PLACEHOLDERS))}, "
                "and `$$` for a literal `$`."
            )

    def fill(self) -> str:
        """The prefix with its placeholders replaced by the current date and the running code."""
        code = CodeVersion.detect()
        return self.substitute(
            date=datetime.now().strftime(self.DATE_FORMAT),
            version=code.remind_mfa_version,
            hash=code.short_sha,
        )


def batch_export_path(base_path: str, prefix: str) -> str:
    """Return the batch export folder, creating its name once and reusing it across model runs."""
    global _BATCH_EXPORT_PATH
    if _BATCH_EXPORT_PATH is None:
        _BATCH_EXPORT_PATH = Path(base_path) / (ExportPrefixTemplate(prefix).fill() + "_batch")
    return _BATCH_EXPORT_PATH


class ModelNames(str, Enum):
    PLASTICS = "plastics"
    STEEL = "steel"
    CEMENT = "cement"


def get_model_class(name: ModelNames) -> type["CommonModel"]:

    match name:
        case ModelNames.PLASTICS:
            from remind_mfa.plastics.plastics_model import PlasticsModel

            return PlasticsModel
        case ModelNames.STEEL:
            from remind_mfa.steel.steel_model import SteelModel

            return SteelModel
        case ModelNames.CEMENT:
            from remind_mfa.cement.cement_model import CementModel

            return CementModel


def init_model(cfg: dict) -> "CommonModel":
    """Choose an MFA subclass and return an initialized instance."""

    if "model" not in cfg:
        raise ValueError("'model' must be given.")
    model = ModelNames(cfg["model"])
    return get_model_class(model)(cfg=cfg)


def clip_negative_arr(arr: fd.FlodymArray) -> fd.FlodymArray:
    """Set negative values of an array to 0, with a warning.

    Args:
        arr: Array to clip. If it has a region dimension (r), the warning lists the regions with
            values below a small negative threshold.

    Returns:
        The array with negative values set to 0.
    """
    min_value = arr.values.min()
    if min_value >= 0:
        return arr
    small_negative_threshold = -1e-6
    if min_value < small_negative_threshold:
        message = f"{arr.name} <0 (smallest: {min_value})"
        if "r" in arr.dims:
            negative_regions = [
                r for r in arr.dims["r"].items if arr[r].values.min() < small_negative_threshold
            ]
            message += f" in regions {negative_regions}"
        logging.warning(f"{message}! Correcting negative values to 0.")
    return arr.maximum(0)


def prefix_from_module(module: str) -> str:
    if len(module) < 2:
        raise ValueError("Module name must be at least 2 characters long")
    return module[:2]


def module_from_prefix(prefix: str) -> str:
    for model in ModelNames:
        if prefix_from_module(model.value) == prefix:
            return model.value
    raise ValueError(f"Unknown prefix: {prefix}")


class RemindMFABaseModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        protected_namespaces=(),
        arbitrary_types_allowed=True,
        use_attribute_docstrings=True,
    )
