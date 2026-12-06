"""`python -m bondengine`: end-to-end run on the sample data, then the benchmark."""

from pathlib import Path

from . import benchmark, cli

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    cli.run(str(ROOT / "data" / "sample_bonds.json"), str(ROOT / "output"))
    benchmark.run(n=20000, seed=42, workers=2)


if __name__ == "__main__":
    main()
