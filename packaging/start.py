"""Both programs in the pack start here: the Lab itself, and lab-ai-link, which Claude or Codex starts."""
import sys
from pathlib import Path

if Path(sys.executable).stem == "lab-ai-link":
    from trading_lab.ai_link import main
else:
    from trading_lab.__main__ import main

main()
