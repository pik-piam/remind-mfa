from collections.abc import Generator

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
