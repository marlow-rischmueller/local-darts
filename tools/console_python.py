"""Run the Windows launcher target with its latched console cancellation."""

import _thread
import _winapi
import ctypes
import os
import runpy
import sys
import threading
from ctypes import wintypes


def main() -> None:
    cancellation = _winapi.OpenEventW(_winapi.SYNCHRONIZE, False, os.environ.pop("LOCALDARTS_CONSOLE_CANCEL"))
    if _winapi.WaitForSingleObject(cancellation, 0) == _winapi.WAIT_OBJECT_0:
        raise SystemExit(130)

    # For the HW1 tool, let the latched event deliver Ctrl+C/Break exactly once.
    # The server can additionally install its own native handler for console close.
    handler_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    register = ctypes.WinDLL("kernel32", use_last_error=True).SetConsoleCtrlHandler
    register.argtypes = (handler_type, wintypes.BOOL)
    handler = handler_type(lambda event: event in (0, 1))
    if not register(handler, True):
        raise ctypes.WinError(ctypes.get_last_error())

    def watch():
        _winapi.WaitForSingleObject(cancellation, _winapi.INFINITE)
        _thread.interrupt_main()

    # Keep the handle valid until process exit, including while the waiting thread is active.
    threading.Thread(target=watch, name="console-cancel", daemon=True).start()
    try:
        target, *args = sys.argv[1:]
        if target == "-m":
            sys.argv = args
            sys.path[0] = os.getcwd()
            runpy.run_module(args[0], run_name="__main__", alter_sys=True)
        else:
            sys.argv = [target, *args]
            sys.path[0] = os.path.dirname(os.path.abspath(target))
            runpy.run_path(target, run_name="__main__")
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    finally:
        register(handler, False)


if __name__ == "__main__":
    main()
