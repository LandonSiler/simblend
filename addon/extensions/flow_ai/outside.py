# SPDX-License-Identifier: GPL-3.0-or-later
"""The door for AI apps outside of Blender. mcp_bridge.py, which such an app starts, connects here.

It listens on this computer only, and only to who can read the word in door.json in the user's own folder.
"""
import json
import os
import secrets
import socket
import threading

LONGEST = 4 << 20       # bytes of one request
_now = {'server': None, 'word': "", 'path': None, 'last': 0.0}


def running():
    return _now['server'] is not None


def start(folder, answer):
    """answer(tool, input) is called in a thread of its own, and returns (text, whether it went wrong)."""
    stop()
    server = socket.create_server(("127.0.0.1", 0))
    word, path = secrets.token_hex(24), os.path.join(folder, "door.json")
    if os.path.exists(path):
        os.remove(path)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump({'port': server.getsockname()[1], 'word': word}, file)
    _now.update(server=server, word=word, path=path)
    threading.Thread(target=_listen, args=(server, word, answer), daemon=True).start()


def stop():
    server, path = _now['server'], _now['path']
    if server is None:
        return
    word = _now['word']
    _now.update(server=None, word="", path=None)
    try:
        server.close()
        with open(path) as file:
            ours = json.load(file).get('word') == word      # another Blender may have taken over
        if ours:
            os.remove(path)
    except (OSError, ValueError):
        pass


def _listen(server, word, answer):
    while _now['server'] is server:
        try:
            line, _address = server.accept()
        except OSError:
            return
        threading.Thread(target=_talk, args=(line, word, answer), daemon=True).start()


def _talk(line, word, answer):
    with line:
        try:
            line.settimeout(30)
            with line.makefile("rwb") as file:
                row = json.loads(file.readline(LONGEST))
                if not isinstance(row, dict) or not secrets.compare_digest(str(row.get('word', "")).encode(), word.encode()):
                    return
                line.settimeout(None)
                text, bad = answer(row.get('tool'), row.get('input') or {})
                file.write(json.dumps({'text': text, 'bad': bad}).encode() + b"\n")
        except (OSError, ValueError):
            pass
