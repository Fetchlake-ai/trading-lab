"""Start the Lab on this computer: python -m trading_lab"""
import os

import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "7200"))
    print(f"Fetchlake Trading Lab: open http://localhost:{port} in your browser. Press Ctrl+C here to stop.")
    # 127.0.0.1 = only this computer can reach it. There is no login, so don't put it on the internet.
    uvicorn.run("trading_lab.server:app", host="127.0.0.1", port=port, log_level="warning")
