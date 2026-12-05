import os
import sys

pid = os.getpid()
try:
    os.kill(pid, 0)
    print("Self alive")
except OSError:
    print("Self dead???")

try:
    os.kill(999999, 0) # unlikely to exist
    print("Phantom alive")
except OSError:
    print("Phantom dead")
