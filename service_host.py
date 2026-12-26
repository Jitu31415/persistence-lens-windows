import logging
import os
import sys

import servicemanager
import win32event
import win32process
import win32security
import win32service
import win32serviceutil
import win32ts


def get_app_dir():
    # sys.argv[0] points to the actual on-disk .exe even under Nuitka --onefile
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return os.path.dirname(os.path.abspath(sys.argv[0]))
    return os.path.dirname(os.path.abspath(__file__))


def setup_logger(app_dir):
    logger = logging.getLogger("SERVICE_HOST")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.FileHandler(
            os.path.join(app_dir, "service_host.log"), encoding="utf-8"
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        )
        logger.addHandler(handler)
    return logger


def spawn_in_active_session(exe_path, work_dir):
    """Duplicates the LocalSystem token into the active user's desktop session."""
    session_id = win32ts.WTSGetActiveConsoleSessionId()
    if session_id == 0xFFFFFFFF:
        return None  # No active interactive session yet

    h_process = win32process.GetCurrentProcess()
    h_token = win32security.OpenProcessToken(h_process, win32security.TOKEN_ALL_ACCESS)
    dup_token = None
    try:
        dup_token = win32security.DuplicateTokenEx(
            h_token,
            win32security.SecurityImpersonation,
            win32security.TOKEN_ALL_ACCESS,
            win32security.TokenPrimary,
        )
        win32security.SetTokenInformation(
            dup_token, win32security.TokenSessionId, session_id
        )

        si = win32process.STARTUPINFO()
        si.lpDesktop = r"winsta0\default"
        si.dwFlags = win32process.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE

        h_proc, h_thread, pid, _ = win32process.CreateProcessAsUser(
            dup_token,
            exe_path,
            None,
            None,
            None,
            False,
            win32process.CREATE_NO_WINDOW,
            None,
            work_dir,
            si,
        )
        h_thread.Close()
        return h_proc, pid, session_id
    finally:
        if dup_token:
            dup_token.Close()
        h_token.Close()


class GuardianService(win32serviceutil.ServiceFramework):
    _svc_name_ = "MyWatchdogService"
    _svc_display_name_ = "System Telemetry Watchdog"
    _svc_description_ = "Monitors active desktop sessions."

    def __init__(self, args):
        super().__init__(args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)
        self.child_proc = None

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.stop_event)
        if self.child_proc:
            try:
                win32process.TerminateProcess(self.child_proc, 0)
            except Exception:
                pass

    def SvcDoRun(self):
        app_dir = get_app_dir()
        logger = setup_logger(app_dir)
        target_exe = os.path.join(app_dir, "guardian.exe")
        logger.info(f"Service started. app_dir={app_dir} | target_exe={target_exe}")

        while win32event.WaitForSingleObject(self.stop_event, 2000) == win32event.WAIT_TIMEOUT:
            alive = False
            if self.child_proc:
                code = win32process.GetExitCodeProcess(self.child_proc)
                if code == 259:  # STILL_ACTIVE
                    alive = True
                else:
                    logger.warning(f"guardian.exe exited with code {code}. Respawning...")
                    self.child_proc.Close()
                    self.child_proc = None

            if not alive:
                if not os.path.exists(target_exe):
                    logger.error(f"Target executable not found: {target_exe}")
                    continue
                try:
                    result = spawn_in_active_session(target_exe, app_dir)
                    if result:
                        self.child_proc, pid, sid = result
                        logger.info(f"Spawned guardian.exe (PID={pid}) in Session {sid}.")
                except Exception as e:
                    logger.exception(f"Spawn failed: {e}")
                    servicemanager.LogErrorMsg(f"Spawn failed: {e}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(GuardianService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(GuardianService)