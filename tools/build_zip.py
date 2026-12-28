"""Builds the zip that Blender installs, from any version in this repository.

python tools/build_zip.py                        the files as they are now
python tools/build_zip.py --ref v0.12.0          a version listed in VERSIONS.md
python tools/build_zip.py --ref flow_ai-0.1.0    an extension from when it was its own add-on
python tools/build_zip.py --check released.zip   compare the files inside with a released zip

The zip goes to dist/, which git ignores. It needs Python 3.11 or newer, and git.
"""
import argparse
import io
import os
import subprocess
import sys
import tarfile
import tomllib
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTENSIONS = "addon/extensions/"


def commit(name):
    """The commit of a version, from its tag or else from VERSIONS.md."""
    if subprocess.run(["git", "-C", ROOT, "rev-parse", "-q", "--verify", name + "^{commit}"], capture_output=True).returncode == 0:
        return name
    with open(os.path.join(ROOT, "VERSIONS.md"), encoding="utf-8") as file:
        for line in file:
            cells = [cell.strip() for cell in line.split("|")]
            if len(cells) > 2 and cells[1] == name:
                return cells[2]
    sys.exit(f"There is no version called {name}. VERSIONS.md lists them")


def files(ref):
    """Path and content of every tracked file, from a version or from the folder as it is."""
    if ref:
        data = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", commit(ref)], check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            return {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
    names = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           check=True, capture_output=True).stdout.decode().split("\0")
    found = {}
    for name in filter(None, names):
        path = os.path.join(ROOT, name)
        if os.path.isfile(path):
            with open(path, "rb") as file:
                found[name] = file.read()
    return found


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--ref", help="a version from VERSIONS.md, a tag or a commit, instead of the files as they are now")
    ask.add_argument("--part", help="folder to build, such as addon or entropy_view. Taken from the version if left out")
    ask.add_argument("--check", metavar="ZIP", help="compare with this zip")
    told = ask.parse_args()
    part = told.part
    if not part:
        name = (told.ref or "").rpartition("-")[0]
        part = "entropy_view" if name == "entropy_view" else EXTENSIONS + name if name.startswith("flow_") else "addon"
    part = part.strip("/") + "/"
    every = files(told.ref)
    # Before 0.20.0 the extensions were add-ons with a zip of their own, which a Blender manifest shows
    alone = tuple(name[:-len("blender_manifest.toml")] for name in every
                  if name.startswith(EXTENSIONS) and name.endswith("/blender_manifest.toml"))
    inside = {name[len(part):]: data for name, data in every.items()
              if name.startswith(part) and not (part == "addon/" and name.startswith(alone))}
    if "blender_manifest.toml" not in inside:
        sys.exit(f"{part} is not an add-on in this version")
    manifest = tomllib.loads(inside["blender_manifest.toml"].decode())
    title = "simblend" if manifest["name"] == "SimBlend" else manifest["id"]
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    path = os.path.join(ROOT, "dist", f"{title}-{manifest['version']}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as pack:
        for name in sorted(inside):
            pack.writestr(name, inside[name])
    print(path, len(inside), "files")
    if told.check:
        with zipfile.ZipFile(told.check) as released:
            wanted = {n: released.read(n) for n in released.namelist() if not n.endswith("/")}
        wrong = sorted(n for n in wanted.keys() | inside.keys() if wanted.get(n) != inside.get(n))
        if wrong:
            sys.exit("Different: " + ", ".join(wrong))
        print("Same files and contents as", os.path.basename(told.check))


if __name__ == "__main__":
    main()
