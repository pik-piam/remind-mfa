"""Export the draw.io flowcharts of the documentation to PNG.

The draw.io definition files in `docs/img/drawio/` are the sources of the flowcharts in the
documentation. They are taken from the paper branch (`paper/figures/drawio/`). After editing a
definition file, run this script from the repository root to regenerate the PNG files in
`docs/img/`:

    uv run scripts/export_drawio.py

This requires a local installation of the draw.io desktop app. The draw.io web app and the
Python environment of this repository are not sufficient. Install it with

- Windows: `winget install JGraph.Draw`
- macOS: `brew install --cask drawio`
- Linux: `snap install drawio`, or the `.deb`/`.rpm` package or AppImage from the releases page

or download an installer from https://github.com/jgraph/drawio-desktop/releases.
The script searches for the executable on the PATH and in the default installation folders
(see `DRAWIO_CANDIDATES`). On Linux without a display, run the script with `xvfb-run`.

Figures 1 and 2 of the methodology page are not exported here: figure 1 combines a draw.io
chart with a panel that only exists as a PDF, and figure 2 is a plot of model results.
"""

import os
import shutil
import subprocess
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(add_completion=False)

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = REPO_ROOT / "docs" / "img" / "drawio"
OUTPUT_DIR = REPO_ROOT / "docs" / "img"

# draw.io file name without suffix -> name of the exported PNG in the docs
FIGURE_FILES = {
    "all": "fig3_material_layouts",
    "plastics": "plastics_layout",
    "steel": "steel_layout",
    "cement": "cement_layout",
}

DRAWIO_CANDIDATES = [
    "draw.io",
    "drawio",
    r"C:\Program Files\draw.io\draw.io.exe",
    str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "draw.io" / "draw.io.exe"),
    "/Applications/draw.io.app/Contents/MacOS/draw.io",
]


class DrawioExporter:
    """Exports draw.io definition files to PNG with the draw.io desktop app.

    Args:
        source_dir: Folder with the `.drawio` definition files.
        output_dir: Folder the PNG files are written to.
        scale: Scaling factor of the exported images relative to the diagram size.
    """

    def __init__(self, source_dir: Path, output_dir: Path, scale: float):
        self.source_dir = source_dir
        self.output_dir = output_dir
        self.scale = scale

    @staticmethod
    def find_drawio() -> str:
        """Return the path of the draw.io executable."""
        for candidate in DRAWIO_CANDIDATES:
            path = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
            if path:
                return path
        raise FileNotFoundError(
            "No draw.io desktop installation found. Install it, e.g. with "
            "`winget install JGraph.Draw` (Windows), `brew install --cask drawio` (macOS) or "
            "`snap install drawio` (Linux), or from "
            "https://github.com/jgraph/drawio-desktop/releases, or add it to the PATH."
        )

    def sources(self) -> list[Path]:
        """Return the definition files, checking that each has a PNG name in FIGURE_FILES."""
        sources = sorted(self.source_dir.glob("*.drawio"))
        unmapped = [source.name for source in sources if source.stem not in FIGURE_FILES]
        if unmapped:
            raise KeyError(f"No figure name in FIGURE_FILES for {unmapped}")
        return sources

    def target(self, source: Path) -> Path:
        """Return the PNG path for a definition file."""
        return self.output_dir / f"{FIGURE_FILES[source.stem]}.png"

    def convert(self, drawio: str, source: Path) -> None:
        """Export one definition file to PNG."""
        target = self.target(source)
        target.unlink(missing_ok=True)
        subprocess.run(
            [
                drawio,
                "--export",
                "--format",
                "png",
                "--scale",
                str(self.scale),
                "--output",
                str(target),
                str(source),
            ],
            check=True,
            capture_output=True,
        )
        if not target.exists():
            raise RuntimeError(f"Export failed for {source}")
        print(f"{source.name} -> {target.relative_to(REPO_ROOT)}")

    def export_all(self) -> None:
        """Export all definition files."""
        drawio = self.find_drawio()
        for source in self.sources():
            self.convert(drawio, source)


@app.command()
def main(
    scale: Annotated[
        float, typer.Option(help="Scaling factor of the images relative to the diagram size.")
    ] = 2.0,
) -> None:
    """Export the draw.io flowcharts in docs/img/drawio/ to PNG files in docs/img/."""
    DrawioExporter(SOURCE_DIR, OUTPUT_DIR, scale).export_all()


if __name__ == "__main__":
    app()
