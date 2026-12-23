"""Serialize Windows approval dialogs with input from the server process."""
import win32event


class ApprovalGate:
    def __init__(self, name=None):
        self.handle = win32event.CreateMutex(None, False, name)

    def acquire(self, timeout=0):
        result = win32event.WaitForSingleObject(self.handle, timeout)
        return result in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED)

    def release(self):
        win32event.ReleaseMutex(self.handle)

    def __enter__(self):
        if not self.acquire(win32event.INFINITE):
            raise RuntimeError("Cannot pause remote input for PC approval.")
        return self

    def __exit__(self, *args):
        self.release()
