"""
run.py — ParkinSense 2.0 Unified Launcher
=========================================
Runs either:
  1) Full-Stack Web Application (FastAPI + HTML5/CSS3/Vanilla JS Care Suite)
  2) Streamlit Academic & Research Platform
  3) Both simultaneously

Usage:
    python run.py             # Launches Full-Stack Web App (Default, port 8000)
    python run.py --streamlit # Launches Streamlit Companion App (port 8501)
    python run.py --all       # Launches both
"""

import sys
import os
import subprocess
import webbrowser
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

def wait_for_server_and_open(port=8000, streamlit_port=None, timeout=60):
    import urllib.request
    start = time.time()
    url = f"http://127.0.0.1:{port}/health"
    print(f"[LAUNCHER] Initializing AI models & services... waiting for http://127.0.0.1:{port}")
    fastapi_ready = False
    streamlit_ready = False

    while time.time() - start < timeout:
        if not fastapi_ready:
            try:
                with urllib.request.urlopen(url, timeout=1.0) as resp:
                    if resp.status == 200:
                        print(f"\n[OK] ParkinSense Web Platform is READY: http://127.0.0.1:{port}!")
                        webbrowser.open(f"http://127.0.0.1:{port}")
                        fastapi_ready = True
                        if streamlit_port is None:
                            return
            except Exception:
                pass

        if fastapi_ready and streamlit_port and not streamlit_ready:
            try:
                st_url = f"http://localhost:{streamlit_port}/_stcore/health"
                with urllib.request.urlopen(st_url, timeout=1.0) as resp:
                    if resp.status == 200:
                        print(f"[OK] Streamlit Clinical App is READY: http://localhost:{streamlit_port}!")
                        webbrowser.open(f"http://localhost:{streamlit_port}")
                        streamlit_ready = True
                        return
            except Exception:
                pass

        time.sleep(0.5)

    if not fastapi_ready:
        print(f"\n[!] Web platform initialization took longer than {timeout}s.")
        print(f"    Check the console output above, or manually visit: http://127.0.0.1:{port}")
    if streamlit_port and not streamlit_ready:
        print(f"    Streamlit Companion available at: http://localhost:{streamlit_port}")


def run_fastapi(port=8000, open_browser=True, streamlit_port=None):
    try:
        import uvicorn
        from app import app
    except Exception as e:
        print(f"\n[FATAL ERROR IMPORTING APP]: {e}")
        print("\nTip: Ensure all required dependencies are installed:")
        print("     pip install -r requirements.txt\n")
        import traceback
        traceback.print_exc()
        return

    for test_port in [port, port + 1, port + 2]:
        try:
            print(f"\n=======================================================")
            print(f"  Starting ParkinSense 2.0 Full-Stack Web Platform")
            print(f"  URL: http://127.0.0.1:{test_port}")
            print(f"  Dashboard: http://127.0.0.1:{test_port}/dashboard/index.html")
            if streamlit_port:
                print(f"  Streamlit: http://localhost:{streamlit_port}")
            print(f"=======================================================\n")
            if open_browser:
                import threading
                t = threading.Thread(
                    target=wait_for_server_and_open,
                    args=(test_port, streamlit_port),
                    daemon=True
                )
                t.start()
            uvicorn.run(app, host="0.0.0.0", port=test_port, log_level="info")
            return
        except OSError as e:
            if "10048" in str(e) or "already in use" in str(e).lower() or "address" in str(e).lower():
                print(f"[!] Port {test_port} already in use. Retrying on port {test_port + 1}...")
                continue
            raise e
        except Exception as e:
            print(f"\n[FATAL ERROR STARTING FASTAPI]: {e}")
            import traceback
            traceback.print_exc()
            break


def run_streamlit(port=8501):
    print(f"\n=======================================================")
    print(f"  Starting ParkinSense 2.0 Streamlit Academic App")
    print(f"  URL: http://localhost:{port}")
    print(f"=======================================================\n")
    cmd = [
        sys.executable, "-m", "streamlit", "run", "app_streamlit.py",
        "--server.port", str(port),
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false"
    ]
    subprocess.run(cmd, cwd=str(BASE_DIR))


def main():
    if "--streamlit" in sys.argv:
        run_streamlit()
    elif "--all" in sys.argv:
        import threading
        t = threading.Thread(target=run_streamlit, daemon=True)
        t.start()
        run_fastapi(port=8000, open_browser=True, streamlit_port=8501)
    else:
        run_fastapi(port=8000, open_browser=True)


if __name__ == "__main__":
    main()
