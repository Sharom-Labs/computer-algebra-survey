"""What a process group uses right now, read from the system itself, because starting `ps` takes too long on a busy computer.

Memory is what the processes have asked for and hold, also where the system has compressed it or moved it to the disk. The resident
size (`rss`) leaves both out: on macOS a program can hold many times its resident size."""
import ctypes
import os
import sys

STOPPED = 4  # SSTOP in sys/proc.h

if sys.platform == "darwin":
    LIBRARY = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    SYSTEM = ctypes.CDLL("/usr/lib/libSystem.dylib")

    class Usage(ctypes.Structure):  # struct rusage_info_v0
        _fields_ = [("uuid", ctypes.c_uint8 * 16), *((name, ctypes.c_uint64) for name in
                    ("user", "system", "idle_wakeups", "interrupt_wakeups", "page_ins", "wired", "resident", "footprint", "started", "ended"))]

    class Timebase(ctypes.Structure):
        _fields_ = [("numerator", ctypes.c_uint32), ("denominator", ctypes.c_uint32)]

    TIMEBASE = Timebase()
    SYSTEM.mach_timebase_info(ctypes.byref(TIMEBASE))

    def members(group):
        pids = (ctypes.c_int * 4096)()
        found = LIBRARY.proc_listpgrppids(group, pids, ctypes.sizeof(pids))
        return [p for p in pids[:max(found, 0)] if p]

    def one(pid):
        """(processor seconds, bytes, whether it is paused), or None if it is gone"""
        usage, state = Usage(), (ctypes.c_uint32 * 34)()  # the second is struct proc_bsdinfo, with the status as its second number
        if LIBRARY.proc_pid_rusage(pid, 0, ctypes.byref(usage)):
            return None
        LIBRARY.proc_pidinfo(pid, 3, ctypes.c_uint64(0), state, ctypes.sizeof(state))
        return (usage.user + usage.system) * TIMEBASE.numerator / TIMEBASE.denominator / 1e9, usage.footprint, state[1] == STOPPED
else:
    def stat(pid):
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rpartition(")")[2].split()  # state, parent, group, ...

    def members(group):
        found = []
        for name in os.listdir("/proc"):
            try:
                if name.isdigit() and int(stat(name)[2]) == group:
                    found.append(int(name))
            except OSError:
                pass
        return found

    def one(pid):
        try:
            fields = stat(pid)
            with open(f"/proc/{pid}/status") as f:
                kilobytes = sum(int(line.split()[1]) for line in f if line.startswith(("VmRSS:", "VmSwap:")))
        except OSError:
            return None
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"), kilobytes * 1024, fields[0] in "Tt"


def group_usage(group):
    """(processor seconds, KB, whether any of them is paused from outside)"""
    found = [x for x in map(one, members(group)) if x]
    return sum(x[0] for x in found), sum(x[1] for x in found) // 1024, any(x[2] for x in found)


def megabytes(pid=None):
    return ((one(pid or os.getpid()) or (0, 0))[1]) >> 20
