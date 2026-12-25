"""start_tunnel.py - Mở Cloudflare Quick Tunnel miễn phí (không bị bóp băng thông như localhost.run).

Chạy:
    python start_tunnel.py
"""
import time
from pycloudflared import try_cloudflare


def main():
    print("Đang khởi tạo Cloudflare Tunnel cho cổng 8000...", flush=True)
    urls = try_cloudflare(port=8000, verbose=False)
    print("\n" + "=" * 60)
    print("  TUNNEL SAN SANG CHO DIFY CLOUD:")
    print(f"  {urls.tunnel}")
    print("=" * 60)
    print("Copy link https://... ở trên dán vào biến API_BASE_URL trong Dify.")
    print("Giữ nguyên cửa sổ này mở khi chạy Dify. Nhấn Ctrl+C để tắt.\n", flush=True)

    try:
        while urls.process.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nĐang đóng tunnel...")
    finally:
        try_cloudflare.terminate(8000)


if __name__ == "__main__":
    main()
