"""Windows helpers, no extra dependencies: Credential Manager (ctypes), toast (PowerShell), message box.
Only imported on Windows paths; pure-Python parts are testable anywhere."""
from __future__ import annotations

import os
import subprocess
import sys

# ---- password in Windows Credential Manager (advapi32) ----
CRED_TYPE_GENERIC, CRED_PERSIST_LOCAL_MACHINE = 1, 2


def _target(service: str, user: str) -> str:
    return f"{service}:{user}"


def _cred_struct():
    import ctypes
    from ctypes import wintypes as w

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR), ("Comment", w.LPWSTR),
                    ("LastWritten", w.FILETIME), ("CredentialBlobSize", w.DWORD),
                    ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", w.DWORD),
                    ("AttributeCount", w.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)]

    return CREDENTIAL


def cred_set(service: str, user: str, password: str) -> None:
    import ctypes

    C = _cred_struct()
    blob = password.encode("utf-16-le")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    c = C(Type=CRED_TYPE_GENERIC, TargetName=_target(service, user), CredentialBlobSize=len(blob),
          CredentialBlob=buf, Persist=CRED_PERSIST_LOCAL_MACHINE, UserName=user)
    if not ctypes.windll.advapi32.CredWriteW(ctypes.byref(c), 0):
        raise RuntimeError(f"could not save to Credential Manager (error {ctypes.GetLastError()})")


def cred_get(service: str, user: str) -> str | None:
    import ctypes

    C = _cred_struct()
    p = ctypes.POINTER(C)()
    if not ctypes.windll.advapi32.CredReadW(_target(service, user), CRED_TYPE_GENERIC, 0, ctypes.byref(p)):
        return None
    try:
        c = p.contents
        return bytes(c.CredentialBlob[: c.CredentialBlobSize]).decode("utf-16-le")
    finally:
        ctypes.windll.advapi32.CredFree(p)


def cred_delete(service: str, user: str) -> None:
    import ctypes

    ctypes.windll.advapi32.CredDeleteW(_target(service, user), CRED_TYPE_GENERIC, 0)


# ---- toast banner (Windows PowerShell 5.1, text passed through env vars: no injection) ----
_TOAST_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent('ToastText02')
$n = $x.GetElementsByTagName('text')
$n.Item(0).AppendChild($x.CreateTextNode($env:CIBUS_T)) | Out-Null
$n.Item(1).AppendChild($x.CreateTextNode($env:CIBUS_B)) | Out-Null
$t = [Windows.UI.Notifications.ToastNotification]::new($x)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show($t)
"""


def toast(title: str, body: str) -> None:
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST_PS],
                   env={**os.environ, "CIBUS_T": title, "CIBUS_B": body}, check=True, timeout=30,
                   capture_output=True)


# ---- sticky message box: runs in its own process so the pid can be tracked and replaced ----
MB_ICON = {"info": 0x40, "notice": 0x40, "warning": 0x30, "critical": 0x10}  # info / exclamation / stop
_BOX_CODE = "import ctypes,sys; ctypes.windll.user32.MessageBoxW(0, sys.argv[1], sys.argv[2], int(sys.argv[3]))"


def message_box_cmd(level: str, text: str, title: str) -> list[str]:
    flags = MB_ICON[level] | 0x40000 | 0x10000  # MB_TOPMOST | MB_SETFOREGROUND
    return [sys.executable, "-c", _BOX_CODE, text, title, str(flags)]
