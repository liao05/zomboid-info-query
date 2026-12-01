"""Start the native Tkinter window; no browser or TCP service is used."""
from pathlib import Path
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parent

def main():
    executable=Path(sys.executable)
    if os.name=='nt' and executable.with_name('pythonw.exe').is_file():
        executable=executable.with_name('pythonw.exe')
    logs=ROOT/'logs';logs.mkdir(exist_ok=True)
    with (logs/'launcher.log').open('ab') as log:
        subprocess.Popen([str(executable),str(ROOT/'desktop_entry.py')],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
