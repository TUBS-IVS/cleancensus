"""Command line: ``extract`` and ``extract-regression`` compute the tables from the raw data, ``draw`` writes the figures."""
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m tools.readme_figures", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract", help="compute the tables from the published census tables (a few minutes)")
    regression = commands.add_parser("extract-regression", help="compute the tables of the two regression figures (about an hour)")
    for command in (extract, regression):
        command.add_argument("--raw", type=Path, default=Path("data/raw"), help="folder with z22/, destatis/ and vg250/")
    draw = commands.add_parser("draw", help="write the figures from the tables (a few seconds)")
    draw.add_argument("--output", type=Path, default=Path("docs/assets/readme"))
    args = parser.parse_args()
    if args.command == "extract":
        from tools.readme_figures.extract import write

        write(args.raw)
    elif args.command == "extract-regression":
        from tools.readme_figures.extract_regression import write

        write(args.raw)
    else:
        from tools.readme_figures.build import draw_all

        draw_all(args.output)


if __name__ == "__main__":
    main()
