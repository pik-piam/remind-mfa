import pytest

from remind_mfa.common.assumptions_doc import AssumptionLog, add_assumption_doc


def document_common_assumption():
    """Stand-in for common code that documents an assumption without access to the model."""
    add_assumption_doc(type="model switch", name="common", description="Shared by all models.")


def document_model_run(log: AssumptionLog, model_name: str):
    """Stand-in for a model run: collects during initialization and run, like `CommonModel`."""
    for step in ["init", "run"]:
        with log.collecting():
            add_assumption_doc(
                type="model assumption", name=f"{model_name} {step}", description="Own."
            )
            document_common_assumption()


def assumption_names(log: AssumptionLog) -> list[str]:
    return [assumption.name for assumption in log.assumptions]


def test_runs_in_one_process_document_only_their_own_assumptions():
    steel, cement, cement_again = AssumptionLog(), AssumptionLog(), AssumptionLog()
    document_model_run(steel, "steel")
    document_model_run(cement, "cement")
    # the same model again, as in a batch matrix
    document_model_run(cement_again, "cement")

    assert assumption_names(steel) == ["steel init", "common", "steel run", "common"]
    assert assumption_names(cement) == ["cement init", "common", "cement run", "common"]
    assert assumption_names(cement_again) == assumption_names(cement)


def test_assumptions_outside_a_collecting_log_raise():
    log = AssumptionLog()
    with log.collecting():
        document_common_assumption()

    with pytest.raises(RuntimeError, match="no assumption log is collecting"):
        document_common_assumption()
    assert assumption_names(log) == ["common"]


def test_nested_logs_restore_the_outer_log():
    outer = AssumptionLog()
    inner = AssumptionLog()
    with outer.collecting():
        with inner.collecting():
            document_common_assumption()
        document_common_assumption()

    assert len(inner.assumptions) == 1
    assert len(outer.assumptions) == 1


def test_missing_value_and_source_render_as_empty_cells():
    log = AssumptionLog()
    with log.collecting():
        add_assumption_doc(type="model switch", name="no value", description="Neither.")
        add_assumption_doc(
            type="literature value", name="with value", description="Both.", value=0.5, source="X"
        )
        add_assumption_doc(type="model switch", name="also no value", description="Neither.")

    table = log.to_markdown()

    assert "nan" not in table.lower()
    rows = {
        cells[1]: cells
        for line in table.splitlines()[2:]
        for cells in [[cell.strip() for cell in line.strip("|").split("|")]]
    }
    header = [cell.strip() for cell in table.splitlines()[0].strip("|").split("|")]
    value, source = header.index("value"), header.index("source")
    assert rows["no value"][value] == "" and rows["no value"][source] == ""
    assert rows["with value"][value] == "0.5" and rows["with value"][source] == "X"


def test_only_missing_values_render_as_empty_cells():
    log = AssumptionLog()
    with log.collecting():
        add_assumption_doc(type="model switch", name="a", description="Neither.")
        add_assumption_doc(type="model switch", name="b", description="Neither.")

    assert "nan" not in log.to_markdown().lower()
