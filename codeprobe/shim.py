"""Runs INSIDE the sandbox, next to the untrusted submission.

Speaks JSON lines with the host. It only ever receives the inputs of the step being executed:
expected values, other test cases and the pass/fail decision stay in the host process.
"""
import asyncio
import contextvars
import functools
import heapq
import inspect
import io
import json
import logging
import os
import random
import resource
import signal
import sys
import types

MAX_STDOUT = 10_000
MAX_REPLY = 900_000

wire_in = os.fdopen(os.dup(0), "r", encoding="utf-8")
wire_out = os.fdopen(os.dup(1), "w", encoding="utf-8")


class Captured(io.TextIOBase):
    """print() output, capped so a chatty submission cannot exhaust memory."""

    def __init__(self):
        self.parts, self.size = [], 0

    def writable(self):
        return True

    def write(self, text):
        room = MAX_STDOUT - self.size
        if room > 0:
            self.parts.append(text[:room])
            self.size += len(text[:room])
        return len(text)

    def take(self):
        text = "".join(self.parts)
        self.parts = []
        return text


captured = Captured()


def send(reply):
    reply["out"] = captured.take()
    try:
        text = json.dumps(reply, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as e:
        text = json.dumps({"error": describe(TypeError(f"returned a value that is not plain JSON data: {e}")), "out": reply["out"]})
    if len(text) > MAX_REPLY:
        text = json.dumps({"output_limit": True, "out": ""})
    wire_out.write(text + "\n")
    wire_out.flush()


def describe(exc):
    """Exception as data: class names (for `raises` matching), message, and the line in solution.py."""
    line = getattr(exc, "lineno", None) if isinstance(exc, SyntaxError) else None
    tb = exc.__traceback__
    while tb:
        if tb.tb_frame.f_code.co_filename == "solution.py":
            line = tb.tb_lineno
        tb = tb.tb_next
    try:
        message = str(exc.msg if isinstance(exc, SyntaxError) else exc)[:2000]
    except BaseException:
        message = "<unprintable>"
    names = [c.__name__ for c in type(exc).__mro__ if c not in (object, BaseException)]
    return {"types": names, "message": message, "line": line}


def snapshot(value):
    """The value as it is now: other tasks may still change the object before the host sees it."""
    try:
        return json.loads(json.dumps(value))
    except (TypeError, ValueError, RecursionError):
        return value  # send() reports it


class VirtualLoop(asyncio.SelectorEventLoop):
    """An event loop on virtual time: sleeps and timeouts are exact and instant."""

    virtual_now = 0.0

    def time(self):
        return self.virtual_now

    def run_in_executor(self, *args):
        raise RuntimeError("threads are not supported here: they cannot be scheduled deterministically")

    def settle(self):
        """Run everything that can run without passing a checkpoint or letting time pass."""
        asyncio._set_running_loop(self)
        try:
            while self._ready:
                self._run_once()
        finally:
            asyncio._set_running_loop(None)

    def next_timer(self, until=None):
        while self._scheduled and self._scheduled[0]._cancelled:
            heapq.heappop(self._scheduled)._scheduled = False
        if not self._scheduled or (until is not None and self._scheduled[0]._when > until):
            return False
        self.virtual_now = max(self.virtual_now, self._scheduled[0]._when)
        asyncio._set_running_loop(self)
        try:
            self._run_once()
        finally:
            asyncio._set_running_loop(None)
        self.settle()
        return True


compiled = functools.cache(compile)  # the same source runs again for every interleaving


class World:
    """One fresh copy of support + solution. Every explored interleaving gets its own."""

    def __init__(self, cfg):
        self.loop = VirtualLoop()
        self.pending = []  # [(label, future)] in arrival order
        self.done = {}
        self.objects = {}
        self.who = contextvars.ContextVar("who", default="main")
        random.seed(0)
        sys.set_asyncgen_hooks(self.loop._asyncgen_firstiter_hook, self.loop._asyncgen_finalizer_hook)

        api = types.ModuleType("codeprobe")
        api.checkpoint, api.now, api.solution_copy = self.checkpoint, self.loop.time, lambda: self.run("solution", cfg["code"])
        sys.modules["codeprobe"] = api
        self.support = self.load("support", cfg["support"])
        self.solution = self.load("solution", cfg["code"])
        self.entry = getattr(self.solution, cfg["entry"]["name"], None)
        if self.entry is None:
            raise NameError(f"your code must define `{cfg['entry']['name']}`")
        self.kind = cfg["entry"]["kind"]

    def load(self, name, source):
        sys.modules[name] = types.ModuleType(name)
        return self.run(name, source, sys.modules[name])

    def run(self, name, source, module=None):
        """Run the source in this module, or in a new one that shares no variables: the same code in another process."""
        if module is None:
            name_here = f"{name}_{len(sys.modules)}"  # registered, so that pickle and dataclasses find the classes of this copy
            module = sys.modules[name_here] = types.ModuleType(name_here)
        exec(compiled(source, f"{name}.py", "exec"), module.__dict__)
        return module

    async def checkpoint(self, label="step"):
        """A point where another task may run. The host decides who continues."""
        future = self.loop.create_future()
        item = (f"{self.who.get()}:{label}", future)
        self.pending.append(item)
        try:
            await future
        finally:
            if item in self.pending:  # cancelled while waiting
                self.pending.remove(item)

    def build(self, value):
        """Turn {"$new": ...} / {"$ref": ...} argument markers into support-code objects."""
        if isinstance(value, list):
            return [self.build(v) for v in value]
        if isinstance(value, dict):
            if "$ref" in value:
                return self.objects[value["$ref"]]
            if "$new" in value:
                made = getattr(self.support, value["$new"])(*self.build(value.get("args", [])))
                if "$as" in value:
                    self.objects[value["$as"]] = made
                return made
            return {k: self.build(v) for k, v in value.items()}
        return value

    def construct(self, init):
        args = self.build(init)
        self.target = self.entry(*args) if self.kind == "class" else self.solution

    def spawn(self, name, step):
        self.done.pop(name, None)  # names may repeat; an old result must never answer a new call
        target = self.objects[step["on"]] if step.get("on") else self.target
        args = self.build(step.get("args", []))

        async def root():
            self.who.set(name)
            if step.get("race"):
                await self.checkpoint("start")
            try:
                result = getattr(target, step["call"])(*args)
                if inspect.isawaitable(result):
                    result = await result
                self.done[name] = {"value": snapshot(result)}
            except BaseException as e:
                self.done[name] = {"raised": describe(e)}

        self.loop.create_task(root())
        self.loop.settle()

    def release(self, index):
        _, future = self.pending.pop(index)
        if not future.done():
            future.set_result(None)
        self.loop.settle()

    def advance(self, seconds):
        until = self.loop.virtual_now + seconds
        while self.loop.next_timer(until):
            pass
        self.loop.virtual_now = until

    def run_alone(self, step):
        """A non-racing call: always take the oldest checkpoint, let time pass when idle."""
        self.spawn("main", step)
        while "main" not in self.done:
            if self.pending:
                self.release(0)
            elif not self.loop.next_timer():
                return {"deadlock": True}
        return self.done["main"]

    def state(self):
        return {"pending": [label for label, _ in self.pending], "done": self.done}


def main():
    cfg = json.loads(wire_in.readline())
    cpu = cfg["cpu_s"]
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    signal.setitimer(signal.ITIMER_REAL, cfg["wall_s"] + 1)  # backstop if the host dies
    null = os.open("/dev/null", os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    sys.stdout = sys.stderr = captured
    logging.getLogger("asyncio").disabled = True  # abandoned tasks are normal when a schedule ends early
    send({"ready": True})

    world = None
    for line in wire_in:
        op = json.loads(line)
        try:
            if op["op"] == "new":
                if world:
                    world.loop.close()  # each loop holds file descriptors
                world = World(cfg)
                send({"loaded": True})
            elif op["op"] == "construct":
                world.construct(op["init"])
                send({"value": None})
            elif op["op"] == "call":
                send(dict(world.run_alone(op)))
            elif op["op"] == "spawn":
                world.spawn(op["name"], {**op, "race": True})
                send(world.state())
            elif op["op"] == "release":
                world.release(op["index"])
                send(world.state())
            elif op["op"] == "tick":
                send({"ticked": world.loop.next_timer(), **world.state()})
            elif op["op"] == "advance":
                world.advance(op["seconds"])
                send({"value": None})
        except BaseException as e:
            send({"raised": describe(e)})


main()
