import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

def ensure_deps():
    try:
        import fastapi, uvicorn, httpx, dotenv  # noqa
    except ImportError:
        print("首次运行，正在安装依赖……")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r",
                               str(ROOT / "backend" / "requirements.txt")])

def main():
    ensure_deps()
    import uvicorn
    from backend.app.config import HOST, PORT
    from backend.app.db import init_db
    init_db()
    url = f"http://{HOST}:{PORT}"
    threading.Timer(2.0, lambda: webbrowser.open(url)).start()
    print(f"平台已启动，浏览器访问 {url}")
    uvicorn.run("backend.app.main:app", host=HOST, port=PORT, log_level="info")

if __name__ == "__main__":
    main()
