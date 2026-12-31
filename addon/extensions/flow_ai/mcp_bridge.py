# SPDX-License-Identifier: GPL-3.0-or-later
"""Lets an AI app that speaks the Model Context Protocol use SimBlend in the Blender that is open.

The app starts this file: python mcp_bridge.py <folder with door.json>. It needs nothing but Python itself.
It speaks both the revision of 2026-07-28, which has no greeting, and the older ones, which begin with "initialize".
"""
import json
import os
import socket
import sys
import threading

if __package__:         # inside the add-on, which only wants the list of tools
    from .words import GUIDE, TOOLS
else:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from words import GUIDE, TOOLS

NEW = "2026-07-28"
OLD = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
PRE = "io.modelcontextprotocol/"
SELF = {'name': "simblend", 'title': "SimBlend in Blender", 'version': "0.2.2"}
CLOSED = ("Blender can't be reached. It has to be open, with Allow AI Apps on This Computer turned on in the Sim Config "
          "tab of SimBlend, under SimBlend Assistant.")
_lock = threading.Lock()


def tools():
    return [{'name': t['name'], 'description': t['description'], 'inputSchema': t['input_schema'],
             'annotations': {'readOnlyHint': t['name'] in {'describe', 'read', 'look', 'validate', 'simulate', 'examine', 'chemistry', 'mix', 'modules', 'structure'}, 'openWorldHint': False}}
            for t in TOOLS]


def ask(name, values):
    """(text, whether it went wrong)"""
    try:
        with open(os.path.join(sys.argv[1], "door.json")) as file:
            door = json.load(file)
        with socket.create_connection(("127.0.0.1", door['port']), timeout=10) as line, line.makefile("rwb") as file:
            line.settimeout(600)
            file.write(json.dumps({'word': door['word'], 'tool': name, 'input': values}).encode() + b"\n")
            file.flush()
            row = json.loads(file.readline())
            return row['text'], row['bad']
    except (OSError, ValueError, KeyError, IndexError):
        return CLOSED, True


def send(row):
    with _lock:
        sys.stdout.write(json.dumps({'jsonrpc': "2.0", **row}) + "\n")
        sys.stdout.flush()


def answer(row):
    method, params, number = row.get('method'), row.get('params') or {}, row.get('id')
    if number is None:      # a notice, which gets no answer
        return
    meta = params.get('_meta') or {}
    version = meta.get(PRE + "protocolVersion")
    modern = version is not None

    def result(values, **more):
        if modern:
            values = {'resultType': "complete", **values, **more, '_meta': {PRE + "serverInfo": SELF}}
        send({'id': number, 'result': values})
    if modern and version != NEW:
        send({'id': number, 'error': {'code': -32022, 'message': "Unsupported protocol version", 'data': {'supported': [NEW, *OLD], 'requested': version}}})
    elif method == 'initialize':
        wish = params.get('protocolVersion')
        result({'protocolVersion': wish if wish in OLD else OLD[0], 'capabilities': {'tools': {}}, 'serverInfo': SELF, 'instructions': GUIDE})
    elif method == 'server/discover' and modern:
        result({'supportedVersions': [NEW, *OLD], 'capabilities': {'tools': {}}, 'instructions': GUIDE}, ttlMs=3600000, cacheScope="private")
    elif method == 'ping':
        result({})
    elif method == 'tools/list':
        result({'tools': tools()}, ttlMs=3600000, cacheScope="private")
    elif method == 'tools/call':
        name = params.get('name')
        if name not in {t['name'] for t in TOOLS}:
            send({'id': number, 'error': {'code': -32602, 'message': f"Unknown tool: {name}"}})
            return
        text, bad = ask(name, params.get('arguments') or {})
        result({'content': [{'type': "text", 'text': text}], 'isError': bad})
    else:
        send({'id': number, 'error': {'code': -32601, 'message': f"Method not found: {method}"}})


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    work = []
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            send({'id': None, 'error': {'code': -32700, 'message': "Parse error"}})
            continue
        for one in row if isinstance(row, list) else [row]:
            if not isinstance(one, dict):
                send({'id': None, 'error': {'code': -32600, 'message': "Invalid Request"}})
            elif one.get('method') == 'tools/call':
                work.append(threading.Thread(target=answer, args=(one,)))
                work[-1].start()
            else:
                answer(one)
    for thread in work:
        thread.join(5)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
