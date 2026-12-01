"""One Blinkythm at a time.

The lock is a named mutex on Windows (a locked file elsewhere), held for as long as the app runs.
A second start that finds the lock taken never runs: it asks the first one to show its window and exits.

The "show" request goes over a local socket. The first instance listens on a free port picked by the
system (port 0), so reserved port ranges (Hyper-V, WSL, Docker) cannot block it, and writes that port to
instance.port in the settings folder. Only 127.0.0.1 is used; nothing leaves the computer.
"""
import os
import socket
import sys
import threading

LOCK_NAME = "Local\\Blinkythm.SingleInstance"
MESSAGE = b"blinkythm:show"
ERROR_ALREADY_EXISTS = 183


def _folder():
    from .config import config_dir
    return config_dir()


class _Lock:
    """Held for the life of the process; released by release() or when the process ends."""

    def __init__(self, name, folder):
        self._handle = None
        self._file = None
        self.held = False
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateMutexW.restype = ctypes.c_void_p
            h = k32.CreateMutexW(None, False, name)
            already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
            if h and already:
                k32.CloseHandle(ctypes.c_void_p(h))
            elif h:
                self._handle, self._k32, self.held = h, k32, True
            else:                                 # could not create a mutex at all: do not block the start
                self.held = True
        else:
            import fcntl
            safe = "".join(c if c.isalnum() else "_" for c in name)
            self._file = open(os.path.join(folder, safe + ".lock"), "a+")
            try:
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.held = True
            except OSError:
                self._file.close()
                self._file = None

    def release(self):
        if self._handle:
            import ctypes
            self._k32.CloseHandle(ctypes.c_void_p(self._handle))
            self._handle = None
        if self._file:
            self._file.close()
            self._file = None


class Instance:
    def __init__(self, lock, sock, port_file):
        self.lock = lock
        self.sock = sock
        self.port_file = port_file
        self._stop = False

    def serve(self, on_show):
        """Call on_show() (from a background thread) whenever another start asks for the window."""
        if self.sock is None:
            return

        def run():
            while not self._stop:
                try:
                    conn, _ = self.sock.accept()
                except OSError:
                    return
                with conn:
                    conn.settimeout(1.0)
                    try:
                        if conn.recv(64).strip() == MESSAGE:
                            on_show()
                    except OSError:
                        pass
        threading.Thread(target=run, name="single-instance", daemon=True).start()

    def close(self):
        """Release the port and the lock. shutdown() wakes a thread blocked in accept()."""
        self._stop = True
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
            try:
                os.remove(self.port_file)
            except OSError:
                pass
        self.lock.release()


def _ask_to_show(port_file):
    try:
        with open(port_file, encoding="ascii") as f:
            port = int(f.read().strip())
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as c:
            c.sendall(MESSAGE)
        return True
    except (OSError, ValueError):
        return False


def acquire(name=LOCK_NAME, folder=None):
    """Instance for the first start; None when another Blinkythm already runs. In that case the running one
    has been asked to show its window (if it could be reached), and this start must exit."""
    folder = folder or _folder()
    port_file = os.path.join(folder, "instance.port")
    lock = _Lock(name, folder)
    if not lock.held:
        _ask_to_show(port_file)
        return None
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        sock.listen(4)
        with open(port_file, "w", encoding="ascii") as f:
            f.write(str(sock.getsockname()[1]))
    except OSError:                               # no "show" signal, but the lock still keeps one copy
        sock.close()
        sock = None
    return Instance(lock, sock, port_file)
