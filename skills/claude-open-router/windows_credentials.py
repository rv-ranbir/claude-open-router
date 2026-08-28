"""Store only this router's OpenRouter key using Windows Credential Manager.

No credential files or Claude credentials are accessed. Generic credentials are
readable by other applications running as the same OS user.
"""
import ctypes
import os

TARGET = 'ClaudeOpenRouter/OpenRouter'
NOT_FOUND = 1168


class FileTime(ctypes.Structure):
    _fields_ = [('low', ctypes.c_uint32), ('high', ctypes.c_uint32)]


class Credential(ctypes.Structure):
    _fields_ = [('Flags', ctypes.c_uint32), ('Type', ctypes.c_uint32),
                ('TargetName', ctypes.c_wchar_p), ('Comment', ctypes.c_wchar_p),
                ('LastWritten', FileTime), ('CredentialBlobSize', ctypes.c_uint32),
                ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)),
                ('Persist', ctypes.c_uint32), ('AttributeCount', ctypes.c_uint32),
                ('Attributes', ctypes.c_void_p), ('TargetAlias', ctypes.c_wchar_p),
                ('UserName', ctypes.c_wchar_p)]


def api():
    if os.name != 'nt':
        raise ValueError('Secure key storage is available only on Windows; use the hidden startup prompt.')
    lib = ctypes.WinDLL('Advapi32.dll', use_last_error=True)
    pointer = ctypes.POINTER(Credential)
    lib.CredWriteW.argtypes = [pointer, ctypes.c_uint32]
    lib.CredWriteW.restype = ctypes.c_int
    lib.CredReadW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                             ctypes.POINTER(pointer)]
    lib.CredReadW.restype = ctypes.c_int
    lib.CredDeleteW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
    lib.CredDeleteW.restype = ctypes.c_int
    lib.CredFree.argtypes = [ctypes.c_void_p]
    lib.CredFree.restype = None
    return lib


def validate_key(key):
    if not isinstance(key, str) or not key or len(key) > 2560 or any(ord(c) < 33 or ord(c) > 126 for c in key):
        raise ValueError('OpenRouter key must be nonempty printable ASCII without spaces (maximum 2560 bytes).')
    return key


def save_key(key, *, target=TARGET):
    raw = validate_key(key).encode('ascii')
    buffer = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    record = Credential(Type=1, TargetName=target, CredentialBlobSize=len(raw),
                        CredentialBlob=buffer, Persist=2, UserName='OpenRouter')
    try:
        if not api().CredWriteW(ctypes.byref(record), 0):
            raise ValueError('Windows Credential Manager could not save the OpenRouter key.')
    finally:
        ctypes.memset(buffer, 0, len(raw))


def load_key(*, target=TARGET):
    lib = api()
    pointer = ctypes.POINTER(Credential)()
    if not lib.CredReadW(target, 1, 0, ctypes.byref(pointer)):
        if ctypes.get_last_error() == NOT_FOUND:
            return None
        raise ValueError('Windows Credential Manager could not read the OpenRouter key.')
    try:
        record = pointer.contents
        if record.CredentialBlobSize > 2560:
            raise ValueError('Saved OpenRouter key has an invalid size; rerun setup.')
        try:
            key = ctypes.string_at(record.CredentialBlob, record.CredentialBlobSize).decode('ascii')
        except UnicodeDecodeError:
            raise ValueError('Saved OpenRouter key is invalid; rerun setup.') from None
        return validate_key(key)
    finally:
        lib.CredFree(pointer)


def delete_key(*, target=TARGET):
    if not api().CredDeleteW(target, 1, 0) and ctypes.get_last_error() != NOT_FOUND:
        raise ValueError('Windows Credential Manager could not remove the OpenRouter key.')
