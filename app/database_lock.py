"""Reserve a database path for the official launcher and its reload worker."""

import os
from pathlib import Path
from stat import S_ISREG


LOCK_DIRECTORY = ".projmemo-locks"


class DatabaseLockError(RuntimeError):
    """A safe startup message that can be printed without a database path."""


class DatabaseLock:
    def __init__(self, handle):
        self.handle = handle

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        if os.name == "nt":
            from _winapi import CloseHandle
            CloseHandle(self.handle)
        else:
            os.close(self.handle)

    def __reduce__(self):
        # Uvicorn starts reload workers with multiprocessing spawn. Duplicate
        # the same open file into each worker so an orphan still owns the lock.
        if os.name == "nt":
            from multiprocessing.context import get_spawning_popen
            return DatabaseLock, (get_spawning_popen().duplicate_for_child(self.handle),)
        from multiprocessing.reduction import DupFd
        return _take_descriptor, (DupFd(self.handle),)


def _take_descriptor(descriptor):
    return DatabaseLock(descriptor.detach())


def _in_use():
    return DatabaseLockError("This database is already in use by another ProjMemo process [DATABASE_IN_USE]. "
                             "Stop that service or set PROJMEMO_DB_PATH to a different database.")


def _open_lock(path):
    if os.name == "nt":
        import _winapi

        open_always = 4
        open_reparse_point = 0x00200000
        try:
            return _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 0, 0, open_always, open_reparse_point, 0)
        except OSError as error:
            if error.winerror == 32:  # ERROR_SHARING_VIOLATION
                raise _in_use() from None
            raise

    import fcntl

    descriptor = os.open(path, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return descriptor
    except BaseException as error:
        os.close(descriptor)
        if isinstance(error, BlockingIOError):
            raise _in_use() from None
        raise


def reserve_database(path: Path) -> DatabaseLock:
    """Keep a persistent, empty lock file separate from SQLite and its journals."""
    try:
        database = path.resolve()
        if any(os.path.normcase(part) == LOCK_DIRECTORY for part in database.parts):
            raise DatabaseLockError("The configured database is in the lock directory [DATABASE_LOCK_FAILED]. "
                                    "Choose a database path outside that directory.")
        try:
            metadata = database.stat()
        except FileNotFoundError:
            pass
        else:
            if S_ISREG(metadata.st_mode) and metadata.st_nlink > 1:
                raise DatabaseLockError("The configured database has multiple hard links [DATABASE_HARDLINK]. "
                                        "Use a database file with a single name.")
        directory = database.parent / LOCK_DIRECTORY
        directory.mkdir(parents=True, exist_ok=True)
        if directory.resolve() != directory:
            raise OSError("Database locks must be stored in the data directory")
        return DatabaseLock(_open_lock(directory / database.name))
    except DatabaseLockError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise DatabaseLockError("Cannot reserve the configured database [DATABASE_LOCK_FAILED]. "
                                "Check the database path and local directory permissions.") from None
