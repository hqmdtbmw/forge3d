"""Build the optional C++ query kernel with a local compiler, without a shell."""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def build(output, compiler=None, force=False):
    output = Path(output).absolute()
    if output.exists() and not force:
        raise FileExistsError(f"{output} exists; use --force to replace it")
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parent / "native" / "query.cpp"
    if compiler is None:
        compiler = os.environ.get("CXX") or ("cl" if os.name == "nt" else "c++")
    cmd = shlex.split(compiler, posix=os.name != "nt")
    if not cmd or not shutil.which(cmd[0]):
        raise FileNotFoundError(f"compiler not found: {compiler}")
    with tempfile.TemporaryDirectory(prefix="forge-build-", dir=output.parent) as temp:
        product = Path(temp) / output.name
        if Path(cmd[0]).stem.lower() in ("cl", "clang-cl"):
            args = [*cmd, "/nologo", "/std:c++17", "/O2", "/EHsc", "/LD", str(source),
                    "/link", "/OUT:" + str(product)]
        elif sys.platform == "darwin":
            args = [*cmd, "-std=c++17", "-O3", "-fPIC", "-dynamiclib", str(source), "-o", str(product)]
        else:
            args = [*cmd, "-std=c++17", "-O3", "-fPIC", "-shared", str(source), "-o", str(product)]
        subprocess.run(args, cwd=temp, check=True)
        os.replace(product, output)
    return output


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--compiler")
    p.add_argument("--force", action="store_true")
    a = p.parse_args(argv)
    try:
        print(build(a.out, a.compiler, a.force))
    except (OSError, subprocess.CalledProcessError) as exc:
        p.exit(2, f"native build: {exc}\n")


if __name__ == "__main__":
    main()
