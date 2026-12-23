from collections.abc import Generator
from pathlib import Path

import pytest

from remind_mfa.common.assumptions_doc import AssumptionLog


@pytest.fixture
def assumption_log() -> Generator[AssumptionLog]:
    """Collect the assumptions documented during the test, as a model run does.

    Needed by tests that call code documenting assumptions without running a model.
    """
    log = AssumptionLog()
    with log.collecting():
        yield log


@pytest.fixture
def scenarios_path(tmp_path: Path) -> Path:
    """Scenario folder with root `ROOT`, its children `B` and `A`, and grandchild `A_CHILD`.

    The children are listed out of alphabetical order to detect sorting, and the file uses the
    trailing-comma layout as well as comment and blank lines of `config/scenarios/inheritance.csv`.
    """
    (tmp_path / "inheritance.csv").write_text(
        "# Scenario inheritance\nscenario,parent,\n\nROOT,\nB,ROOT,\nA,ROOT,\nA_CHILD,A,\n",
        encoding="utf-8",
    )
    return tmp_path
