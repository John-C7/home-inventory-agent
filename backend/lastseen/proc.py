"""Running git with a time limit (spec 057).

Work that can hang (a push to a computer that doesn't answer) runs inside `time_limit`. Every git started there shares what is
left of the time. When it's over, git is stopped together with the programs it started, like ssh.
"""
from __future__ import annotations

import os
import signal
import subprocess
import time
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

_LOOK_S = 0.5           # how often a running git is checked for "stop now"
_POLITE_S = 3.0         # git tidies up its lock files when it's asked to stop, so ask first


class TookTooLong(RuntimeError):
    """The time was over, so the work was stopped."""


class Stopped(RuntimeError):
    """lastseen is closing, so the work was stopped."""


_terminal: ContextVar[bool] = ContextVar("lastseen_terminal", default=False)
_limit: ContextVar[tuple[float, Callable[[], bool]] | None] = ContextVar("lastseen_limit", default=None)


@contextmanager
def time_limit(seconds: float, stop: Callable[[], bool] = lambda: False) -> Iterator[None]:
    token = _limit.set((time.monotonic() + seconds, stop))
    try:
        yield
    finally:
        _limit.reset(token)


@contextmanager
def at_the_terminal() -> Iterator[None]:
    """You're at the command line, and what runs inside may ask you something there, like an ssh passphrase."""
    token = _terminal.set(True)
    try:
        yield
    finally:
        _terminal.reset(token)


def check_time() -> None:
    """For work that isn't git, between two steps."""
    if limit := _limit.get():
        if limit[1]():
            raise Stopped("lastseen is closing.")
        if time.monotonic() >= limit[0]:
            raise TookTooLong("It took too long and was stopped.")


def run(args: list[str], *, input=None, **how) -> subprocess.CompletedProcess:
    """`subprocess.run(args, capture_output=True, …)`, kept to the time limit if there is one."""
    if _limit.get() is None:
        return subprocess.run(args, capture_output=True, input=input, **how)
    check_time()
    group = not _terminal.get()         # a program in a session of its own has no terminal to ask at
    apart = {} if not group else (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True})
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL if input is None else subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, **apart, **how)
    try:
        while True:
            try:
                out, err = proc.communicate(input, timeout=_LOOK_S)
                return subprocess.CompletedProcess(args, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                input = None            # it has it already, and Python refuses to send it twice
                check_time()
    except BaseException:
        _stop(proc, group)
        raise


def _stop(proc: subprocess.Popen, group: bool = True) -> None:
    """The program and everything it started: a push waits in ssh, not in git."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        for sig, wait in ((signal.SIGTERM, _POLITE_S), (signal.SIGKILL, _POLITE_S)):
            try:
                if group:
                    os.killpg(proc.pid, sig)
                else:
                    proc.send_signal(sig)
                proc.wait(wait)
            except (ProcessLookupError, PermissionError):       # over already; macOS says "not permitted" for that
                break
            except subprocess.TimeoutExpired:
                continue
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if pipe:
                pipe.close()        # not read to the end: something that outlived it could keep it open
        except OSError:
            pass
    try:
        proc.wait(_POLITE_S)
    except subprocess.TimeoutExpired:
        pass
