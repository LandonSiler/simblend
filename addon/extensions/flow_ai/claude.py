# SPDX-License-Identifier: GPL-3.0-or-later
"""One streamed request to the Claude API.

The SDK of Anthropic needs compiled packages that differ for every system and version of Blender, so this uses
only what comes with Python.
"""
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request

URL = "https://api.anthropic.com/v1/messages"
VERSION = "2026-10-21"
BETAS = "server-side-fallback-2026-07-01,thinking-display-updates-2026-08-18"
MODELS = (('claude-opus-5-6', "Claude Opus 5.6", "The best choice for most work"),
          ('claude-fable-5-2', "Claude Fable 5.2", "The most able one, at a higher price"),
          ('claude-sonnet-5-6', "Claude Sonnet 5.6", "Costs about half of Opus"),
          ('claude-haiku-5-5', "Claude Haiku 5.5", "The cheapest and fastest, for simple things"))
MOST = 64000
TRIES = 3


class Trouble(Exception):
    """Something the user has to know. kind: KEY, MONEY, NET, BUSY, LONG, REFUSED or OTHER."""

    def __init__(self, kind, text):
        self.kind = kind
        super().__init__(text)


class Stopped(Exception):
    pass


def _context():
    context = ssl.create_default_context()
    if not context.cert_store_stats()['x509_ca']:       # some builds of Blender find none by themselves
        try:
            import certifi
            context.load_verify_locations(certifi.where())
        except ImportError:
            pass
    return context


def body(model, effort, system, tools, messages):
    out = {'model': model, 'max_tokens': MOST, 'stream': True, 'system': system, 'tools': tools, 'messages': messages,
           'output_config': {'effort': effort}, 'cache_control': {'type': "ephemeral"}, 'thinking': {'type': "adaptive"}}
    if model != 'claude-haiku-5-5':
        out['fallbacks'] = "default"
        out['thinking']['display'] = "updates"
    return out


def ask(key, what, on_text=None, on_note=None, stopped=lambda: False, url=None):
    """Send a request and collect the answer: {"content", "stop_reason", "usage"}. on_text and on_note get what comes in."""
    data = json.dumps(what, ensure_ascii=False).encode()
    head = {'content-type': "application/json", 'x-api-key': key, 'anthropic-version': VERSION, 'anthropic-beta': BETAS}
    for turn in range(TRIES):
        said = False

        def text(piece):
            nonlocal said
            said = True
            if on_text:
                on_text(piece)
        try:
            request = urllib.request.Request(url or os.environ.get("FLOW_AI_URL") or URL, data, head)
            with urllib.request.urlopen(request, timeout=180, context=_context()) as page:
                return _collect(page, text, on_note, stopped)
        except urllib.error.HTTPError as err:
            trouble, again = _explain(err), err.code in {429, 500, 502, 503, 504, 529}
            wait = err.headers.get('retry-after', "")
            wait = min(float(wait), 30) if wait.replace(".", "", 1).isdigit() else 2 ** (turn + 1)
        except (urllib.error.URLError, socket.timeout, ConnectionError, ssl.SSLError, EOFError) as err:
            trouble, again, wait = Trouble('NET', f"The Claude API could not be reached ({getattr(err, 'reason', None) or err})"), not said, 2 ** turn
        if not again or turn == TRIES - 1:
            raise trouble
        for _k in range(int(wait * 5)):
            if stopped():
                raise Stopped
            time.sleep(0.2)


def _explain(err):
    try:
        row = json.loads(err.read())['error']
        kind, text = row.get('type', ""), row.get('message', "")
    except (ValueError, KeyError, TypeError, OSError):
        kind, text = "", ""
    if err.code == 401 or kind == 'authentication_error':
        return Trouble('KEY', "The API key was not accepted. Check it in the Extensions tab")
    if err.code == 402 or kind == 'billing_error' or "credit balance" in text:
        return Trouble('MONEY', "Your Anthropic account has no credit left. Add some at platform.claude.com")
    if err.code in {429, 529} or kind in {'rate_limit_error', 'overloaded_error'}:
        return Trouble('BUSY', "The Claude API is busy, or you reached a limit of your account. Try again in a moment")
    if err.code == 413:
        return Trouble('LONG', "This conversation got too long. Start a new one")
    return Trouble('OTHER', f"The Claude API answered with an error ({err.code}): {text or err.reason}")


def _events(page):
    rows = []
    for line in page:
        line = line.decode("utf-8", "replace").rstrip("\r\n")
        if line.startswith("data:"):
            rows.append(line[5:].lstrip())
        elif not line and rows:
            yield json.loads("\n".join(rows))
            rows = []


def _collect(page, on_text, on_note, stopped):
    content, parts, out, done = [], {}, {'stop_reason': None, 'usage': {}}, False
    for event in _events(page):
        if stopped():
            raise Stopped
        kind = event.get('type')
        if kind == 'message_start':
            out['usage'].update(event['message'].get('usage') or {})
        elif kind == 'content_block_start':
            block, at = dict(event['content_block']), event['index']
            while len(content) <= at:
                content.append(None)
            content[at], parts[at] = block, ""
        elif kind == 'content_block_delta':
            block, at, d = content[event['index']], event['index'], event['delta']
            if d['type'] == 'text_delta':
                block['text'] = block.get('text', "") + d['text']
                on_text(d['text'])
            elif d['type'] == 'thinking_delta':
                block['thinking'] = block.get('thinking', "") + d['thinking']
                if on_note and block['thinking'].strip():
                    on_note(block['thinking'].strip())
            elif d['type'] == 'signature_delta':
                block['signature'] = block.get('signature', "") + d['signature']
            elif d['type'] == 'input_json_delta':
                parts[at] += d['partial_json']
            elif d['type'] == 'citations_delta':
                block.setdefault('citations', []).append(d['citation'])
        elif kind == 'content_block_stop':
            block, at = content[event['index']], event['index']
            if block['type'] == 'tool_use':
                block['input'], block['wrong'] = _input(parts[at], block.get('input'))
        elif kind == 'message_delta':
            out['stop_reason'] = event['delta'].get('stop_reason') or out['stop_reason']
            out['usage'].update({k: v for k, v in (event.get('usage') or {}).items() if v is not None})
        elif kind == 'message_stop':
            done = True
            break
        elif kind == 'error':
            row = event.get('error') or {}
            busy = row.get('type') in {'overloaded_error', 'rate_limit_error'}
            raise Trouble('BUSY' if busy else 'OTHER', "The Claude API is busy. Try again in a moment" if busy else
                          f"The Claude API stopped with an error: {row.get('message', '')}")
    if not done:
        raise EOFError("the answer was cut off")
    return {**out, 'content': [b for b in content if b is not None]}


def _input(text, given):
    """(the input of a tool, the text that is no valid JSON)."""
    if not text.strip():
        return given or {}, None
    try:
        value = json.loads(text)
    except ValueError:
        return {}, text
    return (value, None) if isinstance(value, dict) else ({}, text)
