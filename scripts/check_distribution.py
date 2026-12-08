"""Install and smoke-test a built artifact outside the source checkout."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv


def main() -> None:
    dist = Path(sys.argv[1]).resolve()
    pattern = {"wheel": "*.whl", "sdist": "*.tar.gz"}[sys.argv[2]]
    artifacts = list(dist.glob(pattern))
    if len(artifacts) != 1:
        raise SystemExit(f"Expected exactly one {pattern} in {dist}, found {len(artifacts)}")

    with tempfile.TemporaryDirectory(prefix="peonping-install-") as directory:
        root = Path(directory)
        env_dir = root / "venv"
        venv.create(env_dir, with_pip=True)
        python = env_dir / "bin" / "python"
        executable = env_dir / "bin" / "peonping-manager"
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        subprocess.run(
            [str(python), "-m", "pip", "install", str(artifacts[0])],
            cwd=root, env=env, check=True,
        )
        subprocess.run(
            [str(python), "-I", "-c",
             "import pathlib, sys, peonping_manager; "
             "assert pathlib.Path(peonping_manager.__file__).resolve().is_relative_to("
             "pathlib.Path(sys.prefix).resolve())"],
            cwd=root, env=env, check=True,
        )
        subprocess.run([str(executable), "--help"], cwd=root, env=env, check=True)


if __name__ == "__main__":
    main()
