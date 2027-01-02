"""Prepare immutable model and CDN assets. Never connects to or changes a database."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.policies.embedding import ASSETS, local_model, prepare_model  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-only", action="store_true")
    args = parser.parse_args()
    model_dir = BACKEND / ".cache/minilm-model"
    # Downloads are allowed only in this explicit build step, pinned to the existing revision.
    prepare_model(model_dir)
    encoder = local_model(model_dir)
    dimensions = len(next(iter(encoder.embed(["policy readiness"]))))
    if dimensions != 384:
        raise RuntimeError("Prepared model violates the verified 384-dimensional contract")
    if args.model_only:
        print(json.dumps({"model_dimensions": dimensions, "database_operations": 0}))
        return
    npm = "npm.cmd" if os.name == "nt" else "npm"
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=ROOT, check=True)
    environment = {**os.environ, "VITE_API_BASE_URL": ""}
    subprocess.run([npm, "run", "build"], cwd=ROOT, env=environment, check=True)
    shutil.copytree(ROOT / "frontend/dist", ROOT / "public", dirs_exist_ok=True)
    print(
        json.dumps(
            {
                "model_dimensions": dimensions,
                "model_bytes": sum((model_dir / name).stat().st_size for name in ASSETS),
                "frontend": "public",
                "database_operations": 0,
                "api_origin": "same-origin",
            }
        )
    )


if __name__ == "__main__":
    main()
