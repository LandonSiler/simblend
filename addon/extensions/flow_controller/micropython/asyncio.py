# SPDX-License-Identifier: GPL-3.0-or-later
"""Tasks that take turns, on the clock of the simulated board."""
from _board import board


class CancelledError(BaseException):
    pass


class TimeoutError(Exception):
    pass


class _Pause:
    def __init__(self, ready):
        self.ready = ready

    def __await__(self):
        yield self.ready


class Task:
    def __init__(self, coro):
        self.coro, self.ready, self.end, self.value, self.error, self.stop = coro, board.now, False, None, None, False

    def cancel(self):
        self.stop, self.ready = not self.end, board.now
        return self.stop

    def done(self):
        return self.end

    def __await__(self):
        while not self.end:
            yield lambda: self.end
        if self.error:
            raise self.error
        return self.value


_tasks, _now = [], [None]


async def _whole(thing):
    return await thing


def create_task(coro):
    if isinstance(coro, Task) and coro in _tasks or isinstance(coro, Task) and coro.end:
        return coro
    task = coro if isinstance(coro, Task) else Task(coro if hasattr(coro, 'send') else _whole(coro))
    _tasks.append(task)
    return task


ensure_future = create_task


def current_task():
    return _now[0]


def sleep_ms(ms):
    return _Pause(board.now + max(int(ms * 1000), 0))


def sleep(seconds):
    return sleep_ms(seconds * 1000)


def _step(task):
    _now[0] = task
    try:
        task.ready = task.coro.throw(CancelledError()) if task.stop else task.coro.send(None)
        task.stop = False
    except StopIteration as end:
        task.end, task.value = True, end.value
    except CancelledError as err:
        task.end, task.error = True, err
    except Exception as err:
        task.end, task.error = True, err
        return err
    return None


def run(coro):
    main = create_task(coro)
    while not main.end:
        ready = [t for t in _tasks if (t.ready() if callable(t.ready) else t.ready <= board.now)]
        for task in ready:
            err = _step(task)
            if task.end:
                _tasks.remove(task)
                if err and task is not main:
                    print(f"Task exception wasn't retrieved: {type(err).__name__}: {err}")
        board.pass_time(20)
        waits = [t.ready for t in _tasks if not callable(t.ready)]
        if _tasks and not any(callable(t.ready) and t.ready() for t in _tasks) and waits and min(waits) > board.now:
            board.pass_time(min(waits) - board.now)
        elif _tasks and not waits and not any(t.ready() for t in _tasks):
            board.pass_time(1000)       # only a pin or a timer can go on from here
    if main.error:
        raise main.error
    return main.value


async def gather(*coros, return_exceptions=False):
    out = []
    for task in [create_task(c) for c in coros]:
        try:
            out.append(await task)
        except Exception as err:
            if not return_exceptions:
                raise
            out.append(err)
    return out


async def wait_for(coro, timeout):
    task, end = create_task(coro), board.now + timeout * 1e6
    await _Until(lambda: task.end or board.now >= end)
    if not task.end:
        task.cancel()
        raise TimeoutError
    return await task


def wait_for_ms(coro, ms):
    return wait_for(coro, ms / 1000)


class _Until(_Pause):
    pass


class Event:
    def __init__(self):
        self.on = False

    def set(self):
        self.on = True

    def clear(self):
        self.on = False

    def is_set(self):
        return self.on

    async def wait(self):
        if not self.on:
            await _Until(lambda: self.on)
        return True


ThreadSafeFlag = Event


class Lock:
    def __init__(self):
        self.held = False

    def locked(self):
        return self.held

    async def acquire(self):
        if self.held:
            await _Until(lambda: not self.held)
        self.held = True
        return True

    def release(self):
        self.held = False

    async def __aenter__(self):
        await self.acquire()

    async def __aexit__(self, *_err):
        self.release()


class _Loop:
    create_task = staticmethod(create_task)
    run_until_complete = staticmethod(run)

    def run_forever(self):
        run(_forever())


async def _forever():
    while True:
        await sleep_ms(1000)


def get_event_loop():
    return _Loop()


new_event_loop = get_running_loop = get_event_loop


class StreamReader:
    """What the user types, for asyncio.StreamReader(sys.stdin)."""

    def __init__(self, stream, extra=None):
        self.stream = stream

    async def read(self, size=-1):
        await _Until(self.stream.any)
        return self.stream.read(min(size, len(board.typed)) if size > 0 else len(board.typed)).encode()

    async def readline(self):
        await _Until(lambda: self.stream.any() and "\n" in board.typed)
        return self.stream.readline().encode()

    async def readexactly(self, size):
        await _Until(lambda: self.stream.any() >= size)
        return self.stream.read(size).encode()


class StreamWriter:
    def __init__(self, stream, extra=None):
        self.stream = stream

    def write(self, data):
        board.write(data.decode() if isinstance(data, bytes) else data)

    async def drain(self):
        pass
