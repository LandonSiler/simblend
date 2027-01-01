# SimBlend

A Blender add-on that simulates electricity, fluids and chemicals moving through meshes. It was called Flow Network until 0.21.0.

The user guide is [addon/README.md](addon/README.md), and the scripting guide is [addon/API.md](addon/API.md).

## What is where

| Folder | Contents |
|---|---|
| `addon/` | The add-on itself |
| `addon/extensions/` | Aquaponics, Prices, SimBlend Controller and SimBlend Assistant |
| `tests/` | The tests, from 0.20.0 on. They need a built zip and Blender |
| `tools/` | The script that builds the zip |
| `aquaponics_data/` | The aquaponics data set as it was first made |
| `entropy_view/` | An early, separate add-on that was set aside |

## Build the zip

There is nothing to compile: SimBlend is written in Python, and Blender installs it from a zip. Its fast calculations are written in Rust, and
the built files for Windows and Linux are included. Their source and build script are in `addon/native/`. Don't use GitHub's own Download ZIP button for
that, because it packs the whole repository. To make the zip, get the repository with git and run this in its folder, with Python 3.11 or newer:

```
python tools/build_zip.py
```

The zip appears in `dist/`. Install it in Blender with Edit > Preferences > Add-ons > Install from Disk.

To build an older version, use its name from [VERSIONS.md](VERSIONS.md):

```
python tools/build_zip.py --ref v0.12.0
```

Add `--check released.zip` to compare the files inside with a released zip.

## Versions

Each release is one commit, dated when its zip was saved. [VERSIONS.md](VERSIONS.md) lists them all. Before 0.20.0 the extensions were
add-ons with zips of their own, so they have their own lines there, such as `flow_ai-0.1.0`. They sit in `addon/extensions/` from the start, so
that changes are easy to follow.

## Releases on GitHub

When a new version reaches `main`, [.github/workflows/release.yml](.github/workflows/release.yml) builds its zip, checks every file against
`RELEASE.json` and publishes it under Releases. A version that already has a release is left alone.

## Run the tests

```
python tests/run_tests.py --blender <path to blender> --zip dist/simblend-0.50.0.zip
```
