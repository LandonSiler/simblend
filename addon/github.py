# SPDX-License-Identifier: GPL-3.0-or-later
"""Gets a newer SimBlend from its repository on GitHub, for updater.py. No bpy here, because it runs in a thread.

main holds RELEASE.json: the version, the folder with the source, and a checksum of each file. A version counts only when all those files are
there and fit, so a push that is not complete is never offered. Without a token it uses Git, which may be signed in on this computer
already, and otherwise GitHub's website address, which is enough for a public repository. Nothing about the user or the scene is sent.
"""
import hashlib
import io
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

ABOUT, BRANCH = "RELEASE.json", "main"
LARGEST, MANY = 100_000_000, 5000
ASK = "GitHub did not let SimBlend in, because the repository is private"


class GitHubError(Exception):
    """access: whether signing in would help."""

    def __init__(self, text, access=False):
        super().__init__(text)
        self.access = access


def number(text):
    return tuple(int(n) for n in re.findall(r"\d+", str(text))[:3])


def proper(repo):
    """owner/name from that or from an address."""
    found = re.fullmatch(r"(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?", repo.strip())
    if not found or found[2] in {".", ".."}:
        raise GitHubError("The repository has to look like owner/name")
    return f"{found[1]}/{found[2]}"


# ---- what a release is

def describe(folder, version, inside):
    """RELEASE.json for the source in a folder. inside: where that folder is in the repository."""
    files = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(names):
            full = os.path.join(root, name)
            with open(full, "rb") as file:
                files[os.path.relpath(full, folder).replace(os.sep, "/")] = hashlib.sha256(file.read()).hexdigest()
    return {'version': version, 'path': inside, 'files': files}


def _release(body):
    try:
        row = json.loads(body)
        files, inside = row['files'], row['path'].strip("/")
        names = [*files, inside or "x"]
        if len(number(row['version'])) != 3 or not files or len(files) > MANY \
                or any(n.startswith("/") or "\\" in n or ":" in n or ".." in n.split("/") for n in names) or not all(isinstance(v, str) for v in files.values()):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        raise GitHubError(f"{ABOUT} on GitHub can't be read") from err
    return {'version': ".".join(map(str, number(row['version']))), 'path': inside, 'files': files}


def assemble(pack, top, row, goal):
    """Write the zip for Blender from an archive of the repository. top: the folder in the archive that holds all."""
    base = top + (row['path'] + "/" if row['path'] else "")
    os.makedirs(goal, exist_ok=True)
    path = os.path.join(goal, f"simblend-{row['version']}.zip")
    try:
        if sum(i.file_size for i in pack.infolist()) > LARGEST:
            raise GitHubError("What GitHub sent is too large to be SimBlend")
        with zipfile.ZipFile(path + ".new", "w", zipfile.ZIP_DEFLATED) as out:
            for name, want in sorted(row['files'].items()):
                body = pack.read(base + name)
                if hashlib.sha256(body).hexdigest() != want:
                    raise KeyError(name)
                out.writestr(name, body)
    except (KeyError, zipfile.BadZipFile, zipfile.zlib.error) as err:
        if os.path.exists(path + ".new"):
            os.remove(path + ".new")
        raise GitHubError(f"SimBlend {row['version']} is not complete on GitHub yet") from err
    os.replace(path + ".new", path)
    return path


# ---- with Git

def git():
    """Where Git is, or None. The folder that Blender was started in never counts."""
    name = "git.exe" if sys.platform == "win32" else "git"
    places = [p.strip('"') for p in os.environ.get("PATH", "").split(os.pathsep)]
    if sys.platform == "win32":
        places += [os.path.join(os.environ.get(k, ""), *more) for k, more in (("ProgramFiles", ("Git", "cmd")), ("LOCALAPPDATA", ("Programs", "Git", "cmd")))]
    return next((os.path.join(p, name) for p in places if os.path.isabs(p) and os.path.isfile(os.path.join(p, name))), None)


def _run(folder, *args, ask=False, seconds=90):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in {"GIT_SSL_CAINFO", "GIT_EXEC_PATH"}}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="always" if ask else "never", LC_ALL="C")
    try:
        done = subprocess.run([git(), "-c", "core.autocrlf=false", "-c", "core.askPass=", *args], cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=seconds, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as err:
        raise GitHubError("GitHub did not answer in time") from err
    except OSError as err:
        raise GitHubError("Git could not be started") from err
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace")
        if re.search(r"Authentication failed|could not read (Username|Password)|terminal prompts disabled|not found|403|401|interactivity|Cannot prompt", said):
            raise GitHubError(ASK, True)
        if re.search(r"Could not resolve|unable to access|timed out|Connection", said):
            raise GitHubError("GitHub can't be reached")
        raise GitHubError("Git reported: " + (said.strip().splitlines() or ["an error"])[-1][:160])
    return done.stdout


def _by_git(repo, known, mine, goal, ask):
    url = f"https://github.com/{repo}.git"
    with tempfile.TemporaryDirectory(prefix="simblend_git_", ignore_cleanup_errors=True) as work:
        said = _run(work, "ls-remote", url, f"refs/heads/{BRANCH}", ask=ask, seconds=300 if ask else 40).split()
        if not said:
            raise GitHubError(f"The repository has no branch {BRANCH}")
        commit = said[0].decode()
        if known and commit == known['commit']:
            return known
        _run(work, "init", "--bare", "--quiet", ".")
        _run(work, "fetch", "--quiet", "--depth", "1", "--no-tags", url, commit, seconds=180)
        if not _run(work, "ls-tree", "--name-only", commit, ABOUT).strip():      # from before there were such files
            return {'commit': commit, 'path': None}
        row = _release(_run(work, "cat-file", "blob", f"{commit}:{ABOUT}"))
        if number(row['version']) <= mine:
            return {'commit': commit, 'path': None}
        body = _run(work, "archive", "--format=zip", commit)
        with zipfile.ZipFile(io.BytesIO(body)) as pack:
            return {'commit': commit, 'path': assemble(pack, "", row, goal)}


# ---- with a token, or without anything for a public repository

class _Careful(urllib.request.HTTPRedirectHandler):
    """The token goes to api.github.com and nowhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise GitHubError("GitHub sent an address that is not safe")
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and new.host != req.host:
            new.remove_header("Authorization")
        return new


def _context():
    context = ssl.create_default_context()
    if not context.cert_store_stats()['x509_ca']:
        try:
            import certifi
            context.load_verify_locations(certifi.where())
        except (ImportError, OSError):
            pass
    return context


def _get(address, token, accept, most):
    request = urllib.request.Request("https://api.github.com/" + address, headers={'Accept': accept, 'User-Agent': "SimBlend", 'X-GitHub-Api-Version': "2022-11-28"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    opener = urllib.request.build_opener(_Careful(), urllib.request.HTTPSHandler(context=_context()))
    try:
        with opener.open(request, timeout=40) as page:
            body = page.read(most + 1)
    except urllib.error.HTTPError as err:
        if err.code == 401 and token:
            raise GitHubError("GitHub does not accept the token. It may have ended", True) from err
        if err.code in {401, 404}:
            raise GitHubError("The token can't read this repository" if token else ASK, True) from err
        if err.code in {403, 429}:
            raise GitHubError("GitHub wants SimBlend to wait before it looks again") from err
        raise GitHubError(f"GitHub answered with error {err.code}") from err
    except (OSError, ValueError) as err:
        raise GitHubError("GitHub can't be reached") from err
    if len(body) > most:
        raise GitHubError("What GitHub sent is too large to be SimBlend")
    return body


def _by_web(repo, known, mine, goal, token):
    commit = _get(f"repos/{repo}/commits/{BRANCH}", token, "application/vnd.github.sha", 1000).decode("ascii", "replace").strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise GitHubError("GitHub's answer can't be read")
    if known and commit == known['commit']:
        return known
    try:
        row = _release(_get(f"repos/{repo}/contents/{ABOUT}?ref={commit}", token, "application/vnd.github.raw+json", 2_000_000))
    except GitHubError as err:
        if err.access:      # the repository can be read, so only the file is missing
            return {'commit': commit, 'path': None}
        raise
    if number(row['version']) <= mine:
        return {'commit': commit, 'path': None}
    body = _get(f"repos/{repo}/zipball/{commit}", token, "application/vnd.github+json", LARGEST)
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as pack:
            return {'commit': commit, 'path': assemble(pack, pack.namelist()[0].split("/")[0] + "/", row, goal)}
    except (zipfile.BadZipFile, IndexError) as err:
        raise GitHubError("GitHub's answer can't be read") from err


def newest(repo, mine, goal, token="", known=None, ask=False):
    """{'commit', 'path'} of main. The path is a zip with a newer version, or None. known: the last answer. ask: Git may open its window to sign in."""
    repo = proper(repo)
    if known and (known.get('repo') != repo or known['path'] and not os.path.isfile(known['path'])):
        known = None
    out = _by_git(repo, known, mine, goal, ask) if not token and git() else _by_web(repo, known, mine, goal, token)
    for name in os.listdir(goal) if os.path.isdir(goal) else ():        # only the newest is kept
        if out['path'] != os.path.join(goal, name):
            try:
                os.remove(os.path.join(goal, name))
            except OSError:
                pass
    return {**out, 'repo': repo}
