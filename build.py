"""
Build Novaload: open this file in Thonny and press F5.
(Or from a terminal: python build.py)

Steps:
  1. Copy the project files to %LOCALAPPDATA%\\NovaloadBuild
     (always writable, so protected/synced project folders don't matter)
  2. Read APP_VERSION from Novaload.py and write the exe's version info
  3. Build the app with PyInstaller (folder mode, no UPX: fewer antivirus
     false alarms and faster start-up)
  4. Build the installer with Inno Setup 6
  5. Copy the installer to an Output folder next to this file
"""
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile

PUBLISHER = "Fremaso"
SRC = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(),
                     "NovaloadBuild")
FILES = ["Novaload.py", "Novaload.ico", "Novaload.bmp", "Novaload-large.bmp",
         "Novaload.iss"]


def step(n, text):
    print(f"\n[{n}/5] {text}", flush=True)


def fail(msg):
    print(f"\nERROR: {msg}", flush=True)
    sys.exit(1)


def run(cmd):
    """Run a command in the build folder and show its output here
    (works inside Thonny, where a normal console isn't available)."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    proc = subprocess.Popen(cmd, cwd=BUILD, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=flags)
    for line in proc.stdout:
        print("   " + line.rstrip(), flush=True)
    return proc.wait()


def check_packages():
    missing = []
    for module, package in (("customtkinter", "customtkinter"),
                            ("mutagen", "mutagen"),
                            ("PyInstaller", "pyinstaller")):
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if not missing:
        return
    print(f"Installing missing packages: {', '.join(missing)} ...", flush=True)
    if run([sys.executable, "-m", "pip", "install", *missing]) != 0:
        fail("Could not install " + ", ".join(missing) + ".\n"
             "In Thonny: Tools > Manage packages, then install them one by one.")


def read_version():
    with open(os.path.join(BUILD, "Novaload.py"), encoding="utf-8") as f:
        m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', f.read(), re.MULTILINE)
    if not m:
        fail("APP_VERSION not found in Novaload.py")
    return m.group(1)


def write_version_info(version):
    nums = [int(n) for n in re.findall(r"\d+", version)][:4]
    nums = tuple(nums + [0] * (4 - len(nums)))
    year = datetime.date.today().year
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', '{PUBLISHER}'),
        StringStruct('FileDescription', 'Novaload - YouTube downloader'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('InternalName', 'Novaload'),
        StringStruct('LegalCopyright', 'Copyright (C) {year} {PUBLISHER}'),
        StringStruct('OriginalFilename', 'Novaload.exe'),
        StringStruct('ProductName', 'Novaload'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    with open(os.path.join(BUILD, "version_info.txt"), "w", encoding="utf-8") as f:
        f.write(text)


def find_iscc():
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return shutil.which("ISCC")


def show_in_explorer(path):
    if sys.platform == "win32":
        subprocess.Popen(["explorer", f"/select,{path}"])


def main():
    print(f"Building Novaload with Python {sys.version.split()[0]}")
    print(f"Python: {sys.executable}")

    step(1, f"Copying project files to {BUILD}")
    os.makedirs(BUILD, exist_ok=True)
    for name in FILES:
        src = os.path.join(SRC, name)
        if not os.path.isfile(src):
            fail(f"{name} is missing. It must be in the same folder as build.py.")
        shutil.copy2(src, os.path.join(BUILD, name))

    step(2, "Reading version")
    version = read_version()
    write_version_info(version)
    print(f"   Version {version}")

    step(3, "Building the app with PyInstaller (takes a minute or two)")
    check_packages()
    rc = run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
              "--windowed", "--noupx", "--name", "Novaload",
              "--icon=Novaload.ico", "--add-data", "Novaload.ico;.",
              "--collect-data", "customtkinter",
              "--version-file", "version_info.txt",
              "Novaload.py"])
    if rc != 0:
        fail("PyInstaller failed. See the messages above.")

    step(4, "Building the installer with Inno Setup")
    iscc = find_iscc()
    if not iscc:
        app_dir = os.path.join(BUILD, "dist", "Novaload")
        print("   Inno Setup 6 was not found (get it from jrsoftware.org).")
        print(f"   The app itself is built here: {app_dir}")
        show_in_explorer(os.path.join(app_dir, "Novaload.exe"))
        return
    if run([iscc, f"/DMyAppVersion={version}", "Novaload.iss"]) != 0:
        fail("Inno Setup failed. See the messages above.")

    step(5, "Copying the installer to your project folder")
    setup_name = f"Novaload-Setup-{version}.exe"
    built = os.path.join(BUILD, "Output", setup_name)
    try:
        out_dir = os.path.join(SRC, "Output")
        os.makedirs(out_dir, exist_ok=True)
        final = os.path.join(out_dir, setup_name)
        shutil.copy2(built, final)
    except OSError as e:
        print(f"   Couldn't copy it there ({e}), so it stays here instead.")
        final = built
    print(f"\nDone!  {final}")
    show_in_explorer(final)


if __name__ == "__main__":
    main()
