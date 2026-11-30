# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Initialize a new project copied from this template."""

import argparse
import keyword
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path


class Arguments(argparse.Namespace):
    name: str


def project_names(value: str) -> tuple[str, str]:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", value):
        raise ValueError("Use a project name containing ASCII letters, digits, dots, underscores, or hyphens.")
    name = re.sub(r"[-_.]+", "-", value).lower()
    package = name.replace("-", "_")
    if not package.isidentifier() or keyword.iskeyword(package):
        raise ValueError("The project name must produce a valid Python package name.")
    if name == "template":
        raise ValueError("Choose a project name other than 'template'.")
    return name, package


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one {old!r}; the template may already be initialized or modified.")
    return text.replace(old, new, 1)


def prepare_files(root: Path, name: str, package: str) -> tuple[dict[Path, bytes], dict[Path, bytes]]:
    project_file = root / "pyproject.toml"
    test_file = root / "tests/test_example.py"
    originals = {path: path.read_bytes() for path in (project_file, test_file, root / "uv.lock")}
    project = originals[project_file].decode("utf-8")
    if tomllib.loads(project)["project"]["name"] != "template":
        raise ValueError("This project has already been initialized.")
    project = replace_once(project, 'name = "template"', f'name = "{name}"')
    project = replace_once(project, 'template = "template:main"', f'{name} = "{package}:main"')
    project = replace_once(project, 'source = ["template"]', f'source = ["{package}"]')
    tomllib.loads(project)
    test = replace_once(originals[test_file].decode("utf-8"), 'name="template"', f'name="{name}"')
    return originals, {project_file: project.encode("utf-8"), test_file: test.encode("utf-8")}


def validate_paths(root: Path, package: str) -> None:
    source = root / "src/template"
    target = root / "src" / package
    environment = root / ".venv"
    backup = root / ".venv.init-backup"
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Expected the original src/template package directory.")
    if target.exists() or target.is_symlink():
        raise ValueError(f"Target package path already exists: {target}")
    if backup.exists() or backup.is_symlink():
        raise ValueError(f"A previous environment backup already exists: {backup}")
    if environment.is_symlink():
        raise ValueError("Refusing to replace a symlinked .venv.")
    if environment.exists() and not (environment.is_dir() and (environment / "pyvenv.cfg").is_file()):
        raise ValueError("Refusing to replace .venv because it is not a virtual environment.")
    if Path(sys.prefix).resolve() == environment.resolve():
        raise ValueError("Run this script using 'uv run --no-project scripts/init_project.py NAME'.")


def restore_environment(environment: Path, backup: Path, *, had_environment: bool) -> None:
    if backup.exists():
        if environment.exists():
            shutil.rmtree(environment)
        backup.rename(environment)
    elif not had_environment and environment.exists():
        shutil.rmtree(environment)


def initialize(root: Path, name: str, package: str) -> None:
    uv = shutil.which("uv")
    if uv is None:
        raise ValueError("uv must be installed and available on PATH.")
    originals, updates = prepare_files(root, name, package)
    validate_paths(root, package)
    python_version = (root / ".python-version").read_text(encoding="utf-8").strip()
    source = root / "src/template"
    target = root / "src" / package
    environment = root / ".venv"
    backup = root / ".venv.init-backup"
    had_environment = environment.exists()
    process_environment = os.environ.copy()
    process_environment.pop("VIRTUAL_ENV", None)
    process_environment["UV_PROJECT_ENVIRONMENT"] = str(environment)
    package_moved = False
    completed = False
    try:
        for path, content in updates.items():
            path.write_bytes(content)
        source.rename(target)
        package_moved = True
        subprocess.run([uv, "--directory", str(root), "lock"], env=process_environment, check=True)
        if had_environment:
            environment.rename(backup)
        subprocess.run(
            [uv, "--directory", str(root), "sync", "--locked", "--dev", "--python", python_version],
            env=process_environment,
            check=True,
        )
        completed = True
    finally:
        if not completed:
            restore_environment(environment, backup, had_environment=had_environment)
            if package_moved:
                target.rename(source)
            for path, content in originals.items():
                path.write_bytes(content)
    if had_environment:
        shutil.rmtree(backup)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="new project name, for example my-project (package: my_project)")
    arguments = parser.parse_args(namespace=Arguments())
    try:
        name, package = project_names(arguments.name)
        initialize(Path(__file__).resolve().parents[1], name, package)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"Initialization failed: {error}\n")
    sys.stdout.write(f"Initialized {name} (package: {package}).\nRun 'uv run --locked {name}' to start.\n")


if __name__ == "__main__":
    main()
