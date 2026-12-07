"""Builds the installed app (decisions 263 and 264): PyInstaller, then the Windows setup or the Mac disk image.

    py -3.12 installer/build.py --version 1.42 --sha <commit>        # what the release workflow runs
    py -3.12 installer/build.py                                     # a local test build: version 0.0

Needs: the tool's packages (tools/requirements.txt), pyinstaller and pillow; on Windows, Inno Setup 6
(iscc) for the setup .exe (without it, only dist/Sloth Tune/ is made); on a Mac, hdiutil (built in).
Output: dist/SlothTune-<v>-setup.exe or dist/SlothTune-<v>-mac.dmg. Nothing here needs a secret.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PKG = os.path.join(REPO, "tools", "slothtune")
DIST = os.path.join(REPO, "dist")
BUILD = os.path.join(REPO, "build", "installer")
NAME = "Sloth Tune"


def write_version(version, sha):
    path = os.path.join(PKG, "_version.py")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f'"""Written by installer/build.py: this build\'s release."""\nVERSION = {version!r}\nSHA = {sha!r}\n'
                 f"BUILT = {int(time.time())}\n")
    return path


def make_icons():
    """The header's mark (a ring and a bar) as the app's icon: .ico for Windows, .png for the Mac
    (PyInstaller turns a .png into an .icns with Pillow)."""
    from PIL import Image, ImageDraw
    os.makedirs(BUILD, exist_ok=True)
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad, ring = 64, 96
    d.ellipse([pad, pad, size - pad, size - pad], fill=(26, 127, 55, 255))
    d.ellipse([pad + ring, pad + ring, size - pad - ring, size - pad - ring], fill=(255, 255, 255, 255))
    w, h = 220, 560
    d.rounded_rectangle([(size - w) // 2, (size - h) // 2, (size + w) // 2, (size + h) // 2], radius=56,
                        fill=(26, 127, 55, 255))
    png = os.path.join(BUILD, "slothtune.png")
    ico = os.path.join(BUILD, "slothtune.ico")
    img.save(png)
    img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return png, ico


def pyinstaller(icon):
    env = dict(os.environ, SLOTHTUNE_ICON=icon, SLOTHTUNE_REPO=REPO)
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                           "--distpath", DIST, "--workpath", os.path.join(BUILD, "work"),
                           os.path.join(HERE, "slothtune.spec")], env=env, cwd=REPO)


def find_iscc():
    for p in (shutil.which("iscc"), r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"):
        if p and os.path.isfile(p):
            return p
    return None


def windows_setup(version):
    iscc = find_iscc()
    if not iscc:
        print("[WARN] Inno Setup 6 (iscc) not found: built dist/Sloth Tune/ only, no setup .exe.")
        return None
    subprocess.check_call([iscc, f"/DAppVersion={version}", f"/DRepo={REPO}", f"/O{DIST}",
                           os.path.join(HERE, "slothtune.iss")])
    return os.path.join(DIST, f"SlothTune-{version}-setup.exe")


def mac_dmg(version):
    app = os.path.join(DIST, f"{NAME}.app")
    stage = os.path.join(BUILD, "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    subprocess.check_call(["ditto", app, os.path.join(stage, f"{NAME}.app")])
    os.symlink("/Applications", os.path.join(stage, "Applications"))   # drag the app onto Applications
    out = os.path.join(DIST, f"SlothTune-{version}-mac.dmg")
    if os.path.exists(out):
        os.remove(out)
    subprocess.check_call(["hdiutil", "create", "-volname", NAME, "-srcfolder", stage, "-ov", "-format", "UDZO", out])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="0.0")
    ap.add_argument("--sha", default="")
    a = ap.parse_args()
    version_file = write_version(a.version, a.sha)
    try:
        png, ico = make_icons()
        pyinstaller(ico if sys.platform == "win32" else png)
        out = windows_setup(a.version) if sys.platform == "win32" else mac_dmg(a.version) if sys.platform == "darwin" else None
    finally:
        os.remove(version_file)   # baked into the build; the repo stays as it was
    print(f"[ OK ] built {out or os.path.join(DIST, NAME)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
