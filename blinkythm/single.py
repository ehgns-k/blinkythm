"""One Blinkythm at a time.

The first instance listens on a fixed local port. A second start connects to it, asks it to show its
window and exits, so there is never a second tray icon. Only 127.0.0.1 is used; nothing leaves the computer.
"""
import socket
import sys
import threading

PORT = 47613
MESSAGE = b"blinkythm:show"


class Instance:
    def __init__(self, sock):
        self.sock = sock
        self._stop = False

    def serve(self, on_show):
        """Call on_show() (from a background thread) whenever another start asks for the window."""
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
        """Release the port. shutdown() wakes a thread blocked in accept(); close() alone does not on Linux."""
        self._stop = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def acquire(port=PORT):
    """Instance for the first start; None when another Blinkythm already runs (it was asked to show itself).
    If the port is taken by some other program, this start goes ahead without the check."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:                                   # still refuses a second listener, but ignores old connections
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", port))
        s.listen(4)
        return Instance(s)
    except OSError:
        s.close()
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as c:
            c.sendall(MESSAGE)
        return None
    except OSError:
        return _NoInstance()


class _NoInstance:
    def serve(self, on_show):
        pass

    def close(self):
        pass
