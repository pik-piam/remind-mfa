import pytest

from remind_mfa.common import assumptions_doc


@pytest.fixture(autouse=True)
def clean_assumptions():
    assumptions_doc._assumptions.clear()
    yield
    assumptions_doc._assumptions.clear()


def _register(name: str = "a") -> None:
    assumptions_doc.add_assumption_doc(type="calibration", name=name, description="text")


def test_identical_registration_is_stored_once():
    for _ in range(3):
        _register()

    assert len(assumptions_doc.assumptions_df()) == 1


def test_different_names_are_kept():
    _register("a")
    _register("b")

    assert list(assumptions_doc.assumptions_df()["name"]) == ["a", "b"]


def test_unknown_type_is_rejected():
    with pytest.raises(ValueError):
        assumptions_doc.add_assumption_doc(type="ad-hoc fix", name="a", description="text")
