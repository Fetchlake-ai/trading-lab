# Packs the Lab, with Python and the database inside, so people don't install anything else.
# Build: pyinstaller packaging/lab.spec
import os
import sys
from PyInstaller.utils.hooks import collect_data_files

NAME = "Fetchlake Trading Lab"
a = Analysis(["start.py"], pathex=[os.path.dirname(SPECPATH)],
             datas=[("../trading_lab/static", "trading_lab/static"), ("../trading_lab/asx_holidays.txt", "trading_lab"),
                    ("../trading_lab/suggested_tests.json", "trading_lab"), ("../LICENSE", ".")] + collect_data_files("tzdata"),
             hiddenimports=["tzdata", "duckdb"], excludes=["tkinter", "pytest", "pandas", "matplotlib"])
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=NAME, console=False)
files = COLLECT(exe, a.binaries, a.datas, name=NAME)
if sys.platform == "darwin":
    # LSUIElement: the Lab lives in the browser, so it doesn't need a Dock icon of its own.
    BUNDLE(files, name=NAME + ".app", bundle_identifier="ai.fetchlake.tradinglab", info_plist={"LSUIElement": True})
