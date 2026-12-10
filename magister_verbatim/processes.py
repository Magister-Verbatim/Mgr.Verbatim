"""Cancellation also terminates native children of the stage worker."""
import ctypes, os, signal, threading
from ctypes import wintypes as W

class Basic(ctypes.Structure):
    _fields_=[('PerProcessUserTimeLimit',ctypes.c_longlong),('PerJobUserTimeLimit',ctypes.c_longlong),
              ('LimitFlags',W.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),
              ('ActiveProcessLimit',W.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',W.DWORD),('SchedulingClass',W.DWORD)]
class IO(ctypes.Structure):
    _fields_=[(x,ctypes.c_ulonglong) for x in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class Extended(ctypes.Structure):
    _fields_=[('BasicLimitInformation',Basic),('IoInfo',IO),('ProcessMemoryLimit',ctypes.c_size_t),
              ('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]

class ProcessJob:
    def __init__(self,process):
        self.lock = threading.Lock()
        if os.name != 'nt':
            # Runner starts this process as the leader of a fresh session.
            self.handle = process.pid
            return
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        k.CreateJobObjectW.restype=W.HANDLE;k.CreateJobObjectW.argtypes=[ctypes.c_void_p,W.LPCWSTR]
        k.SetInformationJobObject.argtypes=[W.HANDLE,ctypes.c_int,ctypes.c_void_p,W.DWORD]
        k.AssignProcessToJobObject.argtypes=[W.HANDLE,W.HANDLE];k.CloseHandle.argtypes=[W.HANDLE]
        self.kernel=k;self.handle=k.CreateJobObjectW(None,None)
        limits=Extended();limits.BasicLimitInformation.LimitFlags=0x2000
        if not self.handle or not k.SetInformationJobObject(self.handle,9,ctypes.byref(limits),ctypes.sizeof(limits)) or not k.AssignProcessToJobObject(self.handle,W.HANDLE(int(process._handle))):
            process.kill()
            if self.handle:k.CloseHandle(self.handle)
            self.handle=None;raise OSError('Cannot isolate child process')
    def close(self):
        with self.lock:
            handle, self.handle = self.handle, None
            if handle is None:
                return
            if os.name == 'nt':
                self.kernel.CloseHandle(handle)
            else:
                try:
                    os.killpg(handle, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

