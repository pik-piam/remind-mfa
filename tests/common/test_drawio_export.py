"""Tests for the consistency of the draw.io flowchart sources with the exported docs images."""

import importlib.util
from pathlib import Path
from types import ModuleType

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "export_drawio.py"


def _load_export_script() -> ModuleType:
    """Import scripts/export_drawio.py, which is not part of the remind_mfa package."""
    spec = importlib.util.spec_from_file_location("export_drawio", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_drawio_source_is_mapped_to_an_existing_png():
    export_drawio = _load_export_script()
    exporter = export_drawio.DrawioExporter(
        export_drawio.SOURCE_DIR, export_drawio.OUTPUT_DIR, scale=1.0
    )
    sources = exporter.sources()
    assert {source.stem for source in sources} == set(export_drawio.FIGURE_FILES)
    for source in sources:
        assert exporter.target(source).is_file(), f"No exported PNG for {source.name}"
