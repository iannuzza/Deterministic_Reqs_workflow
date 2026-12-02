"""Emit Final SysML timing milestones on the normal execution log stream."""

from contextlib import contextmanager
from datetime import datetime
import sys
from time import perf_counter
from typing import Iterator


@contextmanager
def timed_step(step: str) -> Iterator[None]:
    start = perf_counter()
    print(f"[FINAL_SYSML_TIMING] START | {datetime.now().astimezone().isoformat(timespec='milliseconds')} | {step}",
          file=sys.stderr, flush=True)
    outcome = "FAIL"
    try:
        yield
        outcome = "OK"
    finally:
        elapsed = perf_counter() - start
        print(f"[FINAL_SYSML_TIMING] END | {datetime.now().astimezone().isoformat(timespec='milliseconds')} | "
              f"{step} | {outcome} | elapsed_s={elapsed:.3f}", file=sys.stderr, flush=True)
