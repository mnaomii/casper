"""One backend per data directory (data/backend.lock): a second one must refuse to start."""

import os

import pytest

from bvl.core.instance_lock import AlreadyRunning, InstanceLock


def test_second_lock_on_same_dir_is_refused(tmp_path):
    first = InstanceLock(tmp_path).acquire()
    try:
        with pytest.raises(AlreadyRunning, match="already running"):
            InstanceLock(tmp_path).acquire()
    finally:
        first.release()


def test_lock_is_free_again_after_release(tmp_path):
    InstanceLock(tmp_path).acquire().release()
    again = InstanceLock(tmp_path).acquire()
    again.release()


def test_lock_file_holds_pid_and_dir_is_created(tmp_path):
    lock = InstanceLock(tmp_path / "data").acquire()
    try:
        assert (tmp_path / "data" / "backend.lock").read_text().strip() == str(os.getpid())
    finally:
        lock.release()


def test_other_dirs_are_independent(tmp_path):
    a = InstanceLock(tmp_path / "a").acquire()
    b = InstanceLock(tmp_path / "b").acquire()
    a.release()
    b.release()


def test_acquire_twice_on_same_object_is_a_no_op(tmp_path):
    lock = InstanceLock(tmp_path)
    assert lock.acquire() is lock.acquire()
    lock.release()
    lock.release()          # second release does nothing
