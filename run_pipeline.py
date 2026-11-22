from __future__ import annotations

import argparse
from pathlib import Path

from src.pipeline import run_pipeline
from src.project import ProjectProfile


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the topic-agnostic research pipeline.")
    parser.add_argument("--project", required=True, help="Path to a project directory.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    project = Path(args.project)
    config_path = project / "project.yaml" if project.is_dir() else project
    profile = ProjectProfile.from_yaml(config_path)
    run_pipeline(profile)


if __name__ == "__main__":
    main()
