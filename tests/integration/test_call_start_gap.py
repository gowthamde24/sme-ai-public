"""The gap between two call starts on the REAL database (migration 20261231998770), with real
processes and the real PostgREST. No phone company, nobody is dialled: a "start" here is the moment
a process may dial. pgTAP (451_call_start_gap.test.sql) proves the rules inside one transaction;
only this can show the race."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import operator_sql
import pytest
from conftest import Stack, User

API = Path(__file__).resolve().parents[2] / "services" / "ai-api"
FREE = "update ops.call_start_gap set next_start = now() - interval '1 hour' where only_row"

# one API process: takes start times one after the other through the app's own client and prints the
# moment each call would be dialled; with `die` it is killed right after its first reservation
PROCESS = """
import json, os, sys, time
from app.rpc_base import RpcClient
from app.telephony.call_start_gap import CallStartGap
a = json.load(sys.stdin)
gap = CallStartGap(RpcClient(a["rest"], a["key"]), lambda: a["token"])
while time.time() < a["at"]:
    time.sleep(0.001)
for _ in range(a["calls"]):
    slot = gap.reserve()
    if a["die"]:
        os._exit(9)
    assert slot is not None
    slot.wait()
    assert slot.in_time()
    print(time.time(), flush=True)
"""


@pytest.fixture(scope="module")
def server(stack: Stack, signup: Any) -> Iterator[User]:
    user = signup("call-gap", mfa=False)
    operator_sql.sql(f"select app.operator_register_scheduler('{user.email}')")
    try:
        yield user
    finally:
        operator_sql.sql(f"select app.operator_remove_scheduler('{user.email}')")
        operator_sql.sql(FREE)


def start(stack: Stack, user: User, calls: int, at: float, *, die: bool = False) -> Any:
    process = subprocess.Popen(  # noqa: S603 - our own interpreter and our own text
        [sys.executable, "-c", PROCESS],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": str(API)},
    )
    body = {"rest": stack.rest, "key": stack.anon_key, "token": user.token}
    assert process.stdin is not None
    process.stdin.write(json.dumps({**body, "calls": calls, "at": at, "die": die}))
    process.stdin.close()
    process.stdin = None
    return process


def moments(process: Any) -> list[float]:
    out, err = process.communicate(timeout=60)
    assert process.returncode == 0, err
    return [float(line) for line in out.split()]


def test_two_processes_at_once_never_start_within_1_2_seconds(stack: Stack, server: User) -> None:
    operator_sql.sql(FREE)
    at = time.time() + 5   # both are ready by then and ask at the same moment
    both = [start(stack, server, 3, at), start(stack, server, 3, at)]
    starts = sorted(t for p in both for t in moments(p))
    assert len(starts) == 6
    assert min(b - a for a, b in zip(starts, starts[1:], strict=False)) >= 1.2, starts


def test_a_process_killed_after_reserving_blocks_nobody(stack: Stack, server: User) -> None:
    operator_sql.sql(FREE)
    dead = start(stack, server, 1, 0.0, die=True)
    dead.communicate(timeout=60)
    assert dead.returncode == 9
    before = time.time()
    (at,) = moments(start(stack, server, 1, 0.0))
    # one lost start time (2.2 seconds) at the most, on top of starting the interpreter
    assert at - before < 30
    left = operator_sql.sql(
        "select extract(epoch from next_start - clock_timestamp()) from ops.call_start_gap"
    )
    assert float(left) <= 2.2
