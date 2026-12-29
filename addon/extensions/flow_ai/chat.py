# SPDX-License-Identifier: GPL-3.0-or-later
"""The conversation. Requests run in a thread of their own, what the assistant wants done runs through tools.py.

What was sent is never changed afterwards, only added to or cut at its end, as the API asks for.
"""
import json
import threading
import traceback

from . import claude, tools
from .words import CHAT, GUIDE, TOOLS

ROUNDS = 40             # requests for one message of the user
SENT = [{**t, 'eager_input_streaming': True} for t in TOOLS]


class Talk:
    def __init__(self):
        self.lock, self.run, self.busy, self.results, self.mark = threading.RLock(), 0, False, [], 0
        self.reset()

    def reset(self):
        self.stop()
        with self.lock:
            self.messages = []      # as the API gets them
            self.entries = []       # as the user sees them: dicts with kind (ME, AI, DO, CARD, BAD) and text
            self.system = None
            self.busy, self.note, self.again, self.size, self.spent = False, "", False, 0, 0
            self.aside, self.job, self.change = [], None, 0

    def add(self, kind, text, **more):
        with self.lock:
            self.entries.append({'kind': kind, 'text': text, **more})
            self.change += 1
            return self.entries[-1]

    def remark(self, text):
        """Something the assistant has to know when the user writes next."""
        if self.messages and text not in self.aside:
            self.aside.append(text)

    # ---- what the user does

    def send(self, text, key, model, effort, index):
        with self.lock:
            if self.busy:
                return
            if self.system is None:
                self.system = CHAT.format(guide=GUIDE, index=index)
            self.add('ME', text.strip())
            for remark in self.aside:
                text = f"({remark})\n{text}"
            self.aside = []
            self.mark = len(self.messages)
            self.messages.append({'role': "user", 'content': [{'type': "text", 'text': text}]})
        self.go(key, model, effort)

    def go(self, key, model, effort):
        """Start, or try once more after something went wrong."""
        with self.lock:
            if self.busy or not self.messages or self.messages[-1]['role'] != "user":
                return
            self.run += 1
            self.busy, self.again, self.note = True, False, "Thinking"
            threading.Thread(target=self._work, args=(self.run, key, model, effort), daemon=True).start()

    def stop(self):
        with self.lock:
            if not self.busy:
                return
            self.run += 1           # the thread finds out that it is no longer wanted
            self.busy, self.note = False, ""
            if self.job:
                tools.cancel(self.job)
            uses = [b['id'] for b in self.messages[-1]['content'] if b['type'] == 'tool_use']
            if uses:                # each of them needs its answer
                known = {r['tool_use_id']: r for r in self.results}
                self.messages.append({'role': "user", 'content': [known.get(n) or _result(n, "Stopped by the user", True) for n in uses]})
            for card in tools.cards:
                if card['state'] == 'OPEN' and card['source'] == 'CHAT':
                    card['state'] = 'OLD'
            self.remark("The user stopped your last answer before it was done.")
            self.add('DO', "Stopped", bad=True)

    # ---- the thread

    def _mine(self, run):
        return self.run == run

    def _work(self, run, key, model, effort):
        try:
            for _round in range(ROUNDS):
                if not self._round(run, key, model, effort):
                    break
            else:
                self._fail(run, "This took many steps, so I stopped here. Press Try Again to go on", True)
        except claude.Stopped:
            pass
        except claude.Trouble as err:
            self._fail(run, str(err), True, err.kind)
        except EOFError:
            self._fail(run, "The answer was cut off on its way", True)
        except Exception as err:
            traceback.print_exc()
            self._fail(run, f"Something went wrong: {err}", True)
        with self.lock:
            if self._mine(run):
                self.busy, self.note = False, ""
                self.change += 1

    def _fail(self, run, text, again, kind='OTHER'):
        with self.lock:
            if self._mine(run):
                self.add('BAD', text, reason=kind)
                self.again = again and bool(self.messages) and self.messages[-1]['role'] == "user"

    def _round(self, run, key, model, effort):
        """One request with what follows from it. Returns whether another one is needed."""
        entry = None

        def on_text(piece):
            nonlocal entry
            with self.lock:
                if self._mine(run):
                    if entry is None:
                        entry = self.add('AI', "")
                    entry['text'] += piece
                    self.change += 1

        def on_note(text):
            with self.lock:
                if self._mine(run):
                    self.note = " ".join(text.split())[-160:]
                    self.change += 1
        with self.lock:
            if not self._mine(run):
                raise claude.Stopped
            what = claude.body(model, effort, self.system, SENT, list(self.messages))
        try:
            back = claude.ask(key, what, on_text, on_note, lambda: not self._mine(run))
        except Exception:
            with self.lock:         # half an answer is not part of the conversation, so it is not shown as one
                if self._mine(run) and entry in self.entries:
                    self.entries.remove(entry)
            raise
        with self.lock:
            if not self._mine(run):
                raise claude.Stopped
            use, why = back['usage'], back['stop_reason']
            self.size = sum(use.get(k) or 0 for k in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens'))
            self.spent += self.size
            if why == 'refusal':
                del self.messages[self.mark:]
                self._fail(run, "Claude declined to answer this. Put it in other words", False, 'REFUSED')
                return False
            if why not in {'end_turn', 'tool_use', 'stop_sequence'}:
                self._fail(run, "The answer got too long and was dropped. Ask for a smaller step"
                           if why == 'max_tokens' else "This conversation got too long. Start a new one" if why == 'model_context_window_exceeded'
                           else "The answer could not be used", why == 'schema_enforcement_failed', 'LONG')
                return False
            faults = {b['id']: b.pop('wrong') for b in back['content'] if b['type'] == 'tool_use' and 'wrong' in b}
            uses = [b for b in back['content'] if b['type'] == 'tool_use']
            if not back['content']:
                return False
            self.messages.append({'role': "assistant", 'content': back['content']})
            self.results = []
            if why != 'tool_use' or not uses:
                return False
        for block in uses:
            fault = faults.get(block['id'])
            if fault is not None:
                self._keep(run, _result(block['id'], json.dumps({'INVALID_JSON': fault[:4000]}), True))
                continue
            job = tools.Job(block['name'], block['input'])
            with self.lock:
                if not self._mine(run):
                    raise claude.Stopped
                self.note, self.job = _doing(block), job
                self.change += 1
            tools.submit(job)
            job.done.wait()
            with self.lock:
                if not self._mine(run):
                    raise claude.Stopped
                self.job = None
                self.add('DO', job.short or f"{block['name'].replace('_', ' ').capitalize()} did not work", bad=job.bad)
                self._keep(run, _result(block['id'], job.text, job.bad))
        with self.lock:
            if not self._mine(run):
                raise claude.Stopped
            self.messages.append({'role': "user", 'content': self.results})
            self.note = "Thinking"
        return True

    def _keep(self, run, result):
        with self.lock:
            if self._mine(run):
                self.results.append(result)


def _result(number, text, bad=False):
    return {'type': "tool_result", 'tool_use_id': number, 'content': text or "Done", **({'is_error': True} if bad else {})}


def _doing(block):
    return {'describe': "Looking up parts", 'read': "Reading the scene", 'validate': "Checking a plan", 'build': "Building", 'change': "Changing a part",
            'remove': "Deleting", 'connect': "Connecting", 'disconnect': "Disconnecting", 'simulate': "Simulating", 'examine': "Checking the circuit", 'chemistry': "Looking up chemistry", 'structure': "Looking at the structure", 'mix': "Trying a mixture",
            'repair': "Mending", 'request_run': "Waiting for you"}.get(block['name'], "Working")


talk = Talk()
