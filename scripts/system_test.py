import platform
import socket
import sys

print("=== SmartHatch Raspberry Pi Test ===")
print("Hostname:", socket.gethostname())
print("Operating System:", platform.system(), platform.release())
print("Architecture:", platform.machine())
print("Python Version:", sys.version.split()[0])
print("Python Executable:", sys.executable)

print("\nSmartHatch Python environment is working!")