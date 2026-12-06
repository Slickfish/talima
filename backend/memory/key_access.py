"""W16 part 5a (run/specs/W16.md E20, E21) — a file made its owner's alone, by its access list and nothing else.

`owner_only(path)` is the one step. It changes nothing of the file but who may open it: never its bytes, its time
or its place (tests/test_w16_s6_key_never_rewritten.py holds that of the instance's key on every path). It never
raises, and it says what it found:

    owner_only    the list was the owner's alone already; nothing was changed
    restricted    it was made so now
    unsupported   nothing keeps a list here: a file system without one, or Wine
    failed        it is not the owner's alone and could not be made so; named by the error's class and number,
                  and on Windows by the call, never by a path

POSIX: the group's and others' bits are removed and none is granted (`mode & 0o700`).

Windows: the list becomes a protected one (no entry inherited from the folder) of one entry, full control to the
account the process runs as. That account is the token's user, by SID, and not "the file's owner": a file made
from an elevated prompt is owned by the Administrators group, and a list for its owner alone would shut the same
person out unelevated. The list is set only when the one read back is not that one already, is read back after,
and is compared in the system's own SDDL spelling of it (the built-in administrator is `LA` there, not its SID).
A list that would shut this process out is put back as it was read. The calls are `advapi32`'s through `ctypes`:
the standard library, and no package.

Wine: its calls answer and keep nothing. Measured on Wine 9.0: the set returns success, the list reads back as it
was, and the file's Unix mode goes from 644 to 775. So under Wine nothing is read or set.

This module reads no file's content and imports nothing of NEXUS.
"""
from __future__ import annotations

import os
import re
import stat

STATES = ("owner_only", "restricted", "unsupported", "failed")
OWNER_ONLY = "D:P(A;;FA;;;{sid})"              # protected; one entry: allow, full control, the account
NO_LIST_ERRORS = (1, 50)                       # ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED: nothing keeps a list
_DACL = re.compile(r"^D:([A-Z_]*)((?:\([^()]*\))*)$")


def _named(e: BaseException) -> str:
    """An error by its class and number, and the call that made it where the error says (Windows): never its
    message, which may hold a path."""
    number = getattr(e, "errno", None)
    call = getattr(e, "strerror", None) if isinstance(e, _CallError) else None
    return f"{type(e).__name__}{'' if number is None else f' {number}'}{f' in {call}' if call else ''}"


def owner_only(path, *, windows=None) -> "tuple[str, str | None]":
    """Make the file at `path` its owner's alone; `(state, detail)`, the state one of STATES. `windows` is the
    object Windows' calls are made through, for a test's stand-in: given, Windows' decisions are taken on any
    platform."""
    try:
        if windows is not None or os.name == "nt":
            return _windows(os.fspath(path), windows if windows is not None else _windows_api())
        return _posix(path)
    except Exception as e:                       # the step stops nothing: a key is made and read whatever it says
        return "failed", _named(e)


def _posix(path) -> "tuple[str, str | None]":
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if not mode & 0o077:
        return "owner_only", None
    os.chmod(path, mode & 0o700)
    kept = stat.S_IMODE(os.stat(path).st_mode)
    if kept & 0o077:
        return "unsupported", f"the file system kept mode {kept:o}"
    return "restricted", f"mode {mode:o} to {kept:o}"


class _CallError(OSError):
    """A Windows call that failed: `errno` its error number, `strerror` the call's name."""


def _same_list(found: str, wanted: str) -> bool:
    """Whether the list read from a file (SDDL) is the one wanted: protected, and the same entries. The other
    flags are the system's own (`AI`, which it adds to a list it has propagated)."""
    a, b = _DACL.match(found or ""), _DACL.match(wanted or "")
    return bool(a and b and "P" in a.group(1) and a.group(2) and a.group(2) == b.group(2))


def _windows(path: str, api) -> "tuple[str, str | None]":
    if api.is_wine():
        return "unsupported", "Wine keeps no access list"
    try:
        sddl = OWNER_ONLY.format(sid=api.user_sid())
        wanted = api.normal(sddl)
        found = api.dacl(path)
        if _same_list(found, wanted):
            return "owner_only", None
        api.set_dacl(path, sddl, True)
        if not _same_list(api.dacl(path), wanted):
            return "unsupported", "the file system did not keep the access list it was given"
    except OSError as e:
        if getattr(e, "errno", None) in NO_LIST_ERRORS:
            return "unsupported", f"the file system keeps no access list (error {e.errno} in {e.strerror})"
        return "failed", f"{type(e).__name__} {e.errno} in {e.strerror}"
    if api.readable(path):
        return "restricted", None
    protected = "P" in (_DACL.match(found or "") or [None, ""])[1]
    try:
        api.set_dacl(path, found, protected)
    except OSError as e:
        return "failed", ("the list for the account alone shut this process out and was not put back "
                          f"(error {e.errno} in {e.strerror}): put it back by hand (icacls <file> /reset)")
    return "failed", "the list for the account alone shut this process out; the list it had was put back"


_api = None


def _windows_api():
    """Windows' calls, bound once in a process."""
    global _api
    if _api is None:
        _api = _WindowsAccess()
    return _api


class _WindowsAccess:
    """`advapi32`'s security calls, each with its types declared: a pointer left to default would be cut to 32
    bits on a 64-bit Python. Exercised under Wine (run/specs/W16.md E21); Windows itself is the operator's gate
    (tests/test_w16_key_access.py K7)."""

    TOKEN_QUERY = 0x0008
    TOKEN_USER = 1
    SE_FILE_OBJECT = 1
    DACL = 0x00000004
    PROTECTED_DACL = 0x80000000
    UNPROTECTED_DACL = 0x20000000
    SDDL_REVISION_1 = 1
    INSUFFICIENT_BUFFER = 122

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes, w, P = ctypes, wintypes, ctypes.POINTER
        self.advapi32 = a = ctypes.WinDLL("advapi32", use_last_error=True)
        self.kernel32 = k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.argtypes, k.GetCurrentProcess.restype = [], w.HANDLE
        k.CloseHandle.argtypes, k.CloseHandle.restype = [w.HANDLE], w.BOOL
        k.LocalFree.argtypes, k.LocalFree.restype = [w.HLOCAL], w.HLOCAL
        a.OpenProcessToken.argtypes, a.OpenProcessToken.restype = [w.HANDLE, w.DWORD, P(w.HANDLE)], w.BOOL
        a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, P(w.DWORD)]
        a.GetTokenInformation.restype = w.BOOL
        a.ConvertSidToStringSidW.argtypes, a.ConvertSidToStringSidW.restype = [w.LPVOID, P(w.LPWSTR)], w.BOOL
        a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w.LPCWSTR, w.DWORD, P(w.LPVOID),
                                                                         P(w.ULONG)]
        a.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = w.BOOL
        a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [w.LPVOID, w.DWORD, w.DWORD, P(w.LPWSTR),
                                                                         P(w.ULONG)]
        a.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = w.BOOL
        a.GetSecurityDescriptorDacl.argtypes = [w.LPVOID, P(w.BOOL), P(w.LPVOID), P(w.BOOL)]
        a.GetSecurityDescriptorDacl.restype = w.BOOL
        a.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD, P(w.LPVOID), P(w.LPVOID), P(w.LPVOID),
                                            P(w.LPVOID), P(w.LPVOID)]
        a.GetNamedSecurityInfoW.restype = w.DWORD
        a.SetNamedSecurityInfoW.argtypes = [w.LPWSTR, ctypes.c_int, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID]
        a.SetNamedSecurityInfoW.restype = w.DWORD
        self.w = w

    def _last(self, call: str) -> _CallError:
        return _CallError(self.ctypes.get_last_error(), call)

    def _free(self, pointer) -> None:
        self.kernel32.LocalFree(self.ctypes.cast(pointer, self.w.HLOCAL))

    def is_wine(self) -> bool:
        try:
            return bool(self.ctypes.WinDLL("ntdll").wine_get_version)
        except (AttributeError, OSError):
            return False

    def user_sid(self) -> str:
        """The SID of the account this process runs as (the token's user), as text."""
        c, w, a = self.ctypes, self.w, self.advapi32
        token = w.HANDLE()
        if not a.OpenProcessToken(self.kernel32.GetCurrentProcess(), self.TOKEN_QUERY, c.byref(token)):
            raise self._last("OpenProcessToken")
        try:
            size = w.DWORD(0)
            a.GetTokenInformation(token, self.TOKEN_USER, None, 0, c.byref(size))
            if c.get_last_error() != self.INSUFFICIENT_BUFFER or not size.value:
                raise self._last("GetTokenInformation")
            buffer = c.create_string_buffer(size.value)
            if not a.GetTokenInformation(token, self.TOKEN_USER, buffer, size, c.byref(size)):
                raise self._last("GetTokenInformation")
            sid = c.cast(buffer, c.POINTER(w.LPVOID))[0]                # TOKEN_USER.User.Sid, its first member
            text = w.LPWSTR()
            if not a.ConvertSidToStringSidW(sid, c.byref(text)):
                raise self._last("ConvertSidToStringSidW")
            try:
                return text.value
            finally:
                self._free(text)
        finally:
            self.kernel32.CloseHandle(token)

    def _descriptor(self, sddl: str):
        descriptor = self.w.LPVOID()
        if not self.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                sddl, self.SDDL_REVISION_1, self.ctypes.byref(descriptor), None):
            raise self._last("ConvertStringSecurityDescriptorToSecurityDescriptorW")
        return descriptor

    def _text(self, descriptor) -> str:
        text = self.w.LPWSTR()
        if not self.advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                descriptor, self.SDDL_REVISION_1, self.DACL, self.ctypes.byref(text), None):
            raise self._last("ConvertSecurityDescriptorToStringSecurityDescriptorW")
        try:
            return text.value
        finally:
            self._free(text)

    def normal(self, sddl: str) -> str:
        """`sddl` as the system itself writes that list."""
        descriptor = self._descriptor(sddl)
        try:
            return self._text(descriptor)
        finally:
            self._free(descriptor)

    def dacl(self, path: str) -> str:
        """The file's access list, as SDDL."""
        descriptor = self.w.LPVOID()
        error = self.advapi32.GetNamedSecurityInfoW(path, self.SE_FILE_OBJECT, self.DACL, None, None, None, None,
                                                    self.ctypes.byref(descriptor))
        if error:
            raise _CallError(error, "GetNamedSecurityInfoW")
        try:
            return self._text(descriptor)
        finally:
            self._free(descriptor)

    def set_dacl(self, path: str, sddl: str, protected: bool = True) -> None:
        """Replace the file's access list with `sddl`'s; protected, no entry is inherited from its folder."""
        c, w = self.ctypes, self.w
        descriptor = self._descriptor(sddl)
        try:
            present, dacl, defaulted = w.BOOL(), w.LPVOID(), w.BOOL()
            if not self.advapi32.GetSecurityDescriptorDacl(descriptor, c.byref(present), c.byref(dacl),
                                                           c.byref(defaulted)) or not present.value:
                raise self._last("GetSecurityDescriptorDacl")
            flags = self.DACL | (self.PROTECTED_DACL if protected else self.UNPROTECTED_DACL)
            error = self.advapi32.SetNamedSecurityInfoW(path, self.SE_FILE_OBJECT, flags, None, None, dacl, None)
            if error:
                raise _CallError(error, "SetNamedSecurityInfoW")
        finally:
            self._free(descriptor)

    def readable(self, path: str) -> bool:
        try:
            with open(path, "rb"):
                return True
        except OSError:
            return False
