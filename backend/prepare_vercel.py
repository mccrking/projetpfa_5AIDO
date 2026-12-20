"""Package the Android demonstration API using a trusted baseline V2 artifact."""

import argparse
import hashlib
import json
from pathlib import Path
from shutil import copyfile


ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = Path("models/baseline_v2/model.joblib")
WEIGHTS_SHA256 = "c9056ca49fb4adbe816120d7cb368ea8bfd16194c5ec10ec0726243957a4cf66"
INFERENCE_REQUIREMENTS = (
    "numpy==2.5.3",
    "scipy==1.18.1",
    "scikit-learn==1.9.1",
    "joblib==1.6.0",
    "spacy==3.8.18",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--weights", type=Path, default=ROOT / WEIGHTS)
    args = parser.parse_args()

    with args.weights.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != WEIGHTS_SHA256:
            parser.error("The baseline V2 weights do not match the demonstration artifact")

    files = {
        Path("backend/__init__.py"),
        *(path.relative_to(ROOT) for path in (ROOT / "backend/app").glob("*.py")),
        *(Path("ai") / name for name in (
            "__init__.py", "assistant.py", "common.py", "inference.py",
            "journal_tools.py", "themes.py",
        )),
        Path("models/baseline_v2/threshold_policy.json"),
    }
    for path in sorted(files):
        if not (ROOT / path).is_file():
            parser.error(f"Missing source file: {path}")

    target = args.destination.resolve()
    target.mkdir(parents=True, exist_ok=False)
    for path in sorted(files | {WEIGHTS}):
        output = target / path
        output.parent.mkdir(parents=True, exist_ok=True)
        copyfile(args.weights if path == WEIGHTS else ROOT / path, output)

    requirements = (ROOT / "backend/requirements.txt").read_text(encoding="utf-8")
    (target / "requirements.txt").write_text(
        requirements.rstrip() + "\n" + "\n".join(INFERENCE_REQUIREMENTS) + "\n",
        encoding="utf-8",
    )
    (target / "app.py").write_text(
        "from backend.app.config import Settings\n"
        "from backend.app.main import create_app\n\n"
        "app = create_app(Settings(ai_runtime='lightweight'))\n",
        encoding="utf-8",
    )
    (target / ".python-version").write_text("3.12\n", encoding="utf-8")
    (target / ".vercelignore").write_text(
        ".env*\n**/__pycache__\n**/*.pyc\n*.db\n", encoding="utf-8",
    )
    config = {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        "framework": "fastapi",
        "regions": ["fra1"],
        "functions": {"app.py": {"includeFiles": "models/baseline_v2/**"}},
    }
    (target / "vercel.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared Vercel deployment in {target}")


if __name__ == "__main__":
    main()
