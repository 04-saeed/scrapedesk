"""The memory and time budget of one import (app/files/guards.py)."""

import os
import threading

from app.files import guards
from app.files.limits import MEGABYTE, Limits


def watch(limits, interval=0.01):
    tripped, reasons = threading.Event(), []

    def on_trip(reason):
        reasons.append(reason)
        tripped.set()

    dog = guards.Watchdog(limits, on_trip, interval)
    return dog, tripped, reasons


def test_using_more_memory_than_allowed_trips_the_guard_with_an_explanation():
    dog, tripped, reasons = watch(Limits(memory_bytes=MEGABYTE))  # this process already uses far more than 1 MB
    dog.start()
    assert tripped.wait(5), "the guard never noticed"
    dog.stop()
    assert len(reasons) == 1, "a trip is reported once"
    assert "MAX_IMPORT_MEMORY_MB" in reasons[0] and "1 MB" in reasons[0] and "memory" in reasons[0]


def test_running_longer_than_allowed_trips_the_guard_with_an_explanation():
    dog, tripped, reasons = watch(Limits(seconds=0))
    dog.start()
    assert tripped.wait(5)
    dog.stop()
    assert "MAX_IMPORT_SECONDS" in reasons[0] and "0 seconds" in reasons[0]


def test_the_time_limit_is_told_in_the_unit_that_reads_naturally():
    assert [guards.how_long(n) for n in (1, 10, 59, 60, 90, 119, 120, 600, 3600, 5400)] == [
        "1 second", "10 seconds", "59 seconds", "1 minute", "90 seconds", "119 seconds", "2 minutes", "10 minutes",
        "60 minutes", "90 minutes"]
    assert guards.how_long(0) == "0 seconds"


def test_within_the_budget_nothing_happens_and_the_peak_is_recorded():
    dog, tripped, reasons = watch(Limits(memory_bytes=64 * 1024 * MEGABYTE, seconds=3600))
    dog.start()
    assert not tripped.wait(0.3)
    dog.stop()
    dog.join(2)
    assert reasons == [] and not dog.is_alive()
    assert dog.peak > 10 * MEGABYTE, "the guard should have measured this process"


def test_a_guard_that_was_stopped_never_trips_afterwards():
    dog, tripped, reasons = watch(Limits(seconds=0), interval=0.2)
    dog.start()
    dog.stop()
    dog.join(2)
    assert not tripped.is_set() and reasons == []


def test_the_guard_does_not_keep_the_program_alive():
    dog, _, _ = watch(Limits())
    assert dog.daemon


def test_leaving_the_process_is_immediate_and_does_not_wait_for_anything(monkeypatch):
    codes = []
    monkeypatch.setattr(os, "_exit", codes.append)
    guards.exit_now()
    guards.exit_now(7)
    assert codes == [2, 7]


def test_the_memory_message_is_checked_before_the_time_message():
    dog, _, _ = watch(Limits(memory_bytes=MEGABYTE, seconds=0))
    assert "memory" in dog.problem()
