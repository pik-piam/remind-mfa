"""Reading and comparing the ``.cs3r``/``.cs4r`` files of madrat outputs.

madrat writes its outputs, e.g. the input data of REMIND (``*_remind.tgz``) or of remind-mfa
(``*_mfa.tgz``), as ``.tgz`` archives into its output folder, which some users also keep
extracted into folders. :class:`MadratFiles` reads either into tidy ``DataFrame`` objects and
:func:`compare_madrat_files` compares two of them file by file, like ``madrat::compareData``.

The two file formats of magclass (see ``magclass::write.magpie``) are both comma-separated with
header lines starting with ``*``:

* ``.cs4r``: one row per value, with the columns year, region, the data dimensions and the value.
* ``.cs3r``: like ``.cs4r``, but the last data dimension is spread over the columns. A header line
  names its items, preceded by one ``dummy`` per index column.

The year and the region column are both optional, the files do not name them. They are recognised
by their values: years are four-digit numbers, regions three upper-case letters (iso3c codes and
REMIND regions alike).

The functions here are free of notebook code so that the notebooks can share them and they can be
unit tested.
"""

import hashlib
import os
import re
import tarfile
from collections.abc import Iterable, Iterator
from io import StringIO
from pathlib import Path, PurePosixPath
from typing import IO

import numpy as np
import pandas as pd
from dotenv import load_dotenv

MADRAT_SUFFIXES = (".cs3r", ".cs4r")
YEAR_COLUMN = "year"
REGION_COLUMN = "region"
VALUE_COLUMN = "value"
DIMENSIONS_NOTE = "dimensions: ("
"""Header note of the files written by mrmfa, naming the columns, e.g.
``* note: dimensions: (Time,Region,value)``."""

_YEAR_PATTERN = re.compile(r"^\d{4}$")
_REGION_PATTERN = re.compile(r"^[A-Z]{3}$")


def madrat_output_folder(repo_root: Path) -> Path:
    """The madrat output folder, from ``MADRAT_OUTPUTFOLDER`` in the environment or ``.env``.

    Args:
        repo_root: Root of the repository, against which a relative folder is resolved.

    Raises:
        FileNotFoundError: If the variable is not set or the folder does not exist.
    """
    load_dotenv(repo_root / ".env")
    folder = os.environ.get("MADRAT_OUTPUTFOLDER")
    if not folder:
        raise FileNotFoundError(
            "MADRAT_OUTPUTFOLDER is not set. Set it in the environment or in the .env file."
        )
    path = Path(folder).expanduser()
    if not path.is_absolute():
        path = repo_root / path
    if not path.is_dir():
        raise FileNotFoundError(f"MADRAT_OUTPUTFOLDER {path} does not exist.")
    return path


def parse_magpie_text(text: str, file_name: str = "") -> pd.DataFrame:
    """Parse the content of a ``.cs3r`` or ``.cs4r`` file into a tidy table.

    Args:
        text: Content of the file.
        file_name: Name of the file; a name ending with ``.cs3r`` selects the wide format.

    Returns:
        One row per value with the columns ``year`` (int) and ``region`` if the file has them,
        one column per data dimension, and ``value`` (float). The data dimensions are named after
        the ``dimensions`` note of the header if there is one, else ``dim1``, ``dim2``, ...
    """
    header_lines = []
    data_lines = []
    for line in text.splitlines():
        if line.startswith("*"):
            header_lines.append(line)
        elif line.strip():
            data_lines.append(line)
    if file_name.endswith(".cs3r") and data_lines:
        column_header = data_lines.pop(0).split(",")
        n_index = sum(1 for column in column_header if column == "dummy")
        wide_items = column_header[n_index:]
    else:
        n_index = None
        wide_items = []
    data = pd.read_csv(
        StringIO("\n".join(data_lines)),
        header=None,
        dtype=str,
        keep_default_na=False,
    )
    if data.empty:
        return pd.DataFrame(columns=[VALUE_COLUMN])
    if n_index is None:
        n_index = data.shape[1] - 1
    index_columns = list(range(n_index))
    if wide_items:
        data.columns = [*index_columns, *wide_items]
        data = data.melt(id_vars=index_columns, var_name="wide", value_name=VALUE_COLUMN)
    else:
        data.columns = [*index_columns, VALUE_COLUMN]
    names = _index_column_names(data[index_columns], header_lines, has_wide=bool(wide_items))
    data.columns = [*names, VALUE_COLUMN]
    if YEAR_COLUMN in data:
        data[YEAR_COLUMN] = data[YEAR_COLUMN].astype(int)
    data[VALUE_COLUMN] = pd.to_numeric(data[VALUE_COLUMN], errors="coerce")
    return data


def _index_column_names(
    index: pd.DataFrame, header_lines: list[str], has_wide: bool
) -> list[str]:
    """Names of the index columns and of the spread dimension of a cs3r file, if any."""
    names = []
    position = 0
    if position < index.shape[1] and _all_match(index.iloc[:, position], _YEAR_PATTERN):
        names.append(YEAR_COLUMN)
        position += 1
    if position < index.shape[1] and _all_match(index.iloc[:, position], _REGION_PATTERN):
        names.append(REGION_COLUMN)
        position += 1
    n_data_dims = index.shape[1] - position + int(has_wide)
    noted = _noted_dimensions(header_lines)
    if noted is not None and len(noted) >= n_data_dims:
        data_dims = noted[len(noted) - n_data_dims :] if n_data_dims else []
    else:
        data_dims = [f"dim{number}" for number in range(1, n_data_dims + 1)]
    return names + data_dims


def _noted_dimensions(header_lines: list[str]) -> list[str] | None:
    """Column names of the ``dimensions`` note without the value column, if there is one."""
    for line in header_lines:
        if DIMENSIONS_NOTE in line:
            names = line.split(DIMENSIONS_NOTE)[1].split(")")[0].split(",")
            return [name.strip() for name in names if name.strip() != VALUE_COLUMN]
    return None


def _all_match(values: pd.Series, pattern: re.Pattern[str]) -> bool:
    return bool(values.map(lambda value: bool(pattern.match(value))).all())


def _data_digest(stream: IO[bytes]) -> str:
    """Hash of the lines of a file that are not part of the ``*`` header."""
    digest = hashlib.sha1()
    for line in stream:
        if not line.startswith(b"*"):
            digest.update(line.rstrip(b"\r\n"))
            digest.update(b"\n")
    return digest.hexdigest()


class MadratFiles:
    """The files of a madrat output, either a ``.tgz`` archive or a folder.

    Members of an archive are addressed by their base name, e.g. ``f_fedemandInd.cs4r``. Reading
    several members of an archive at once (:meth:`read_many`, :meth:`data_digests`) decompresses
    it only once.

    Args:
        path: Path to a ``.tgz`` archive or a folder.
    """

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"{self.path} does not exist.")
        self.is_archive = self.path.is_file()
        self._member_names: dict[str, str] | None = None

    def __repr__(self) -> str:
        return f"MadratFiles({str(self.path)!r})"

    @property
    def label(self) -> str:
        """Name of the archive or folder."""
        return self.path.name

    def all_names(self) -> list[str]:
        """Base names of all files."""
        return sorted(self._members())

    def names(self) -> list[str]:
        """Base names of the ``.cs3r`` and ``.cs4r`` files."""
        return [name for name in self.all_names() if name.endswith(MADRAT_SUFFIXES)]

    def __contains__(self, name: str) -> bool:
        return name in self._members()

    def read_text(self, name: str) -> str:
        """Content of a file as text."""
        return next(self._read_texts([name]))[1]

    def read(self, name: str) -> pd.DataFrame:
        """A ``.cs3r`` or ``.cs4r`` file as tidy table, see :func:`parse_magpie_text`."""
        return parse_magpie_text(self.read_text(name), name)

    def read_many(self, names: Iterable[str]) -> dict[str, pd.DataFrame]:
        """Several ``.cs3r`` or ``.cs4r`` files as tidy tables, by name."""
        return {name: parse_magpie_text(text, name) for name, text in self._read_texts(names)}

    def data_digests(self, names: Iterable[str] | None = None) -> dict[str, str]:
        """Hash of the data of each file, without the header, which holds e.g. creation dates.

        Args:
            names: Files to hash, by default the ``.cs3r`` and ``.cs4r`` files.
        """
        names = self.names() if names is None else list(names)
        return {name: _data_digest(stream) for name, stream in self._open(names)}

    def _members(self) -> dict[str, str]:
        """Path of each file inside the archive or folder, by base name."""
        if self._member_names is None:
            if self.is_archive:
                with tarfile.open(self.path, "r:*") as tar:
                    paths = [member.name for member in tar.getmembers() if member.isfile()]
            else:
                paths = [
                    str(path.relative_to(self.path))
                    for path in self.path.iterdir()
                    if path.is_file()
                ]
            self._member_names = {PurePosixPath(path).name: path for path in paths}
        return self._member_names

    def _read_texts(self, names: Iterable[str]) -> Iterator[tuple[str, str]]:
        for name, stream in self._open(names):
            yield name, stream.read().decode("utf-8")

    def _open(self, names: Iterable[str]) -> Iterator[tuple[str, IO[bytes]]]:
        """Open the given files, in the order of the archive if it is one."""
        members = self._members()
        wanted = list(names)
        missing = [name for name in wanted if name not in members]
        if missing:
            raise KeyError(f"{', '.join(missing)} not found in {self.path}.")
        if not self.is_archive:
            for name in wanted:
                with open(self.path / members[name], "rb") as stream:
                    yield name, stream
            return
        paths = {members[name]: name for name in wanted}
        with tarfile.open(self.path, "r:*") as tar:
            for member in tar:
                if member.name in paths:
                    stream = tar.extractfile(member)
                    if stream is not None:
                        yield paths[member.name], stream


def compare_madrat_files(
    old: MadratFiles,
    new: MadratFiles,
    rtol: float = 1e-6,
    atol: float = 1e-10,
) -> pd.DataFrame:
    """Compare the ``.cs3r`` and ``.cs4r`` files of two madrat outputs, like ``madrat::compareData``.

    Files with the same data apart from the header are identical without being parsed; the others
    are compared value by value.

    Args:
        old: The output compared against.
        new: The output to compare.
        rtol: Relative tolerance of :func:`numpy.isclose` for values to count as equal.
        atol: Absolute tolerance of :func:`numpy.isclose` for values to count as equal.

    Returns:
        One row per file with its ``status`` (``only in old``, ``only in new``, ``identical``,
        ``equal within tolerance``, ``differs``, ``different dimensions``), the number of rows
        on either side and only on either side, and the largest absolute and relative difference
        of the values on both sides.
    """
    old_names, new_names = set(old.names()), set(new.names())
    common = sorted(old_names & new_names)
    old_digests, new_digests = old.data_digests(common), new.data_digests(common)
    rows = [{"file": name, "status": "only in old"} for name in sorted(old_names - new_names)]
    rows += [{"file": name, "status": "only in new"} for name in sorted(new_names - old_names)]
    rows += [
        {"file": name, "status": "identical"}
        for name in common
        if old_digests[name] == new_digests[name]
    ]
    differing = [name for name in common if old_digests[name] != new_digests[name]]
    old_frames, new_frames = old.read_many(differing), new.read_many(differing)
    for name in differing:
        rows.append(
            {"file": name, **_compare_frames(old_frames[name], new_frames[name], rtol, atol)}
        )
    return pd.DataFrame(rows, columns=SUMMARY_COLUMNS).sort_values("file", ignore_index=True)


SUMMARY_COLUMNS = [
    "file",
    "status",
    "rows_old",
    "rows_new",
    "only_in_old",
    "only_in_new",
    "max_abs_diff",
    "max_rel_diff",
]


def join_values(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Outer join of two tidy tables with the same columns on all columns but the value.

    Returns:
        The index columns, ``old``, ``new``, ``abs_diff`` (new - old) and ``rel_diff``
        (abs_diff / |old|, NaN where old is zero).
    """
    keys = [column for column in old.columns if column != VALUE_COLUMN]
    joined = old.merge(new, on=keys, how="outer", suffixes=("_old", "_new")).rename(
        columns={f"{VALUE_COLUMN}_old": "old", f"{VALUE_COLUMN}_new": "new"}
    )
    joined["abs_diff"] = joined["new"] - joined["old"]
    joined["rel_diff"] = joined["abs_diff"] / joined["old"].abs().where(joined["old"] != 0)
    return joined


def _compare_frames(old: pd.DataFrame, new: pd.DataFrame, rtol: float, atol: float) -> dict:
    sizes = {"rows_old": len(old), "rows_new": len(new)}
    if list(old.columns) != list(new.columns):
        return {"status": "different dimensions", **sizes}
    joined = join_values(old, new)
    both = joined.dropna(subset=["old", "new"], how="any")
    only_in_old = int((joined["new"].isna() & joined["old"].notna()).sum())
    only_in_new = int((joined["old"].isna() & joined["new"].notna()).sum())
    equal = np.isclose(both["new"], both["old"], rtol=rtol, atol=atol).all()
    status = "equal within tolerance" if equal and not only_in_old + only_in_new else "differs"
    return {
        "status": status,
        **sizes,
        "only_in_old": only_in_old,
        "only_in_new": only_in_new,
        "max_abs_diff": both["abs_diff"].abs().max() if len(both) else np.nan,
        "max_rel_diff": both["rel_diff"].abs().max() if len(both) else np.nan,
    }


def region_mapping(files: MadratFiles) -> pd.Series:
    """Region of each country of the region mapping that comes with a REMIND input archive.

    Args:
        files: A madrat output containing a ``regionmapping*.csv`` file.

    Returns:
        The region code, indexed by the iso3c country code.
    """
    mapping_names = [name for name in files.all_names() if name.startswith("regionmapping")]
    if len(mapping_names) != 1:
        raise ValueError(f"Expected one regionmapping*.csv in {files.path}, found {mapping_names}.")
    mapping = pd.read_csv(StringIO(files.read_text(mapping_names[0])), sep=";")
    return mapping.set_index("CountryCode")["RegionCode"]
