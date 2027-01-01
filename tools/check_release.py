"""Prepares a release: checks a built zip against RELEASE.json and writes the release notes from NEWS.md.

python tools/check_release.py simblend-0.46.0.zip notes.md
"""
import hashlib
import json
import re
import sys
import zipfile


def main():
    path, notes = sys.argv[1:]
    with zipfile.ZipFile(path) as pack:
        found = {name: pack.read(name) for name in pack.namelist()}
    release = json.loads(open("RELEASE.json", encoding="utf-8").read())
    version, wanted = release["version"], release["files"]
    sums = {name: hashlib.sha256(data).hexdigest() for name, data in found.items()}
    wrong = sorted(name for name in wanted.keys() | sums.keys() if wanted.get(name) != sums.get(name))
    if wrong:
        sys.exit("Not as in RELEASE.json: " + ", ".join(wrong))
    if f'\nversion = "{version}"\n' not in found["blender_manifest.toml"].decode():
        sys.exit("The add-on has another version than RELEASE.json")
    news = re.search(rf"^## {re.escape(version)}[^\n]*\n(.*?)(?=^## |\Z)", found["NEWS.md"].decode(), re.M | re.S)
    with open(notes, "w", encoding="utf-8") as file:
        file.write(f"Download **simblend-{version}.zip** below and install it in Blender with Edit > Preferences > Add-ons > "
                   "Install from Disk. There is nothing to compile.\n\n## What changed\n\n" + (news[1].strip() if news else "See NEWS.md.") + "\n")
    print(len(sums), "files are as in RELEASE.json")


if __name__ == "__main__":
    main()
