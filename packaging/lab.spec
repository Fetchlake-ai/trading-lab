# Packs the Lab, with Python and the database inside, so people don't install anything else.
# Build: pyinstaller packaging/lab.spec
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

NAME = "Fetchlake Trading Lab"
a = Analysis(["start.py"], pathex=[os.path.dirname(SPECPATH)],
             datas=[("../trading_lab/static", "trading_lab/static"), ("../trading_lab/asx_holidays.txt", "trading_lab"),
                    ("../trading_lab/suggested_tests.json", "trading_lab"), ("../LICENSE", ".")] + collect_data_files("tzdata") + copy_metadata("mcp"),
             hiddenimports=["tzdata", "duckdb"] + collect_submodules("mcp.server"), excludes=["tkinter", "pytest", "pandas", "matplotlib"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=False)
# Claude and Codex talk to this one through its input and output, so it has to be a console program.
link = EXE(pyz, a.scripts, [], exclude_binaries=True, name="lab-ai-link", console=True)
files = COLLECT(exe, link, a.binaries, a.datas, name=NAME)
if sys.platform == "darwin":
    # LSUIElement: the Lab lives in the browser, so it doesn't need a Dock icon of its own.
    BUNDLE(files, name=NAME + ".app", bundle_identifier="ai.fetchlake.tradinglab", info_plist={"LSUIElement": True})
