"""The limits work only if the memory and the processor time of a system are measured."""
import signal
import os
import subprocess
import sys
import time

from processes import group_usage


def faults():
    program = "import time\nheld = bytearray(1 << 27)\nheld[::4096] = bytes(1 << 15)\nstart = time.process_time()\nwhile time.process_time() - start < 0.5: pass\nprint('ready', flush=True)\ntime.sleep(60)"
    child = subprocess.Popen([sys.executable, "-c", program], stdout=subprocess.PIPE, start_new_session=True)
    try:
        child.stdout.readline()
        seconds, memory, paused = group_usage(child.pid)
        os.kill(child.pid, signal.SIGSTOP)
        time.sleep(0.2)
        found = [f"{memory} KB instead of at least 131,072"] * (memory < 1 << 17) + [f"{seconds} processor seconds instead of about 0.5"] * (not 0.5 <= seconds < 5)
        return found + ["a paused program isn't noticed"] * (not group_usage(child.pid)[2])
    finally:
        os.killpg(child.pid, signal.SIGKILL)
        child.wait()
