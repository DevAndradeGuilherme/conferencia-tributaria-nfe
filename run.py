import socket
import threading
import time
import webbrowser

import uvicorn

PORT = 8000


def get_local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


def open_browser() -> None:
    time.sleep(1.2)
    webbrowser.open(f"http://127.0.0.1:{PORT}")


if __name__ == "__main__":
    ip = get_local_ip()
    print("=" * 70)
    print("CONFERÊNCIA TRIBUTÁRIA NF-e - v1 definitiva")
    print("=" * 70)
    print(f"Acesso local: http://127.0.0.1:{PORT}")
    print(f"Acesso na rede: http://{ip}:{PORT}")
    print("=" * 70)
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run("app.main:app", host="0.0.0.0", port=PORT, reload=False)
