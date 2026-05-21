import sys
import os
import threading
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from server import app
import config


def start_flask():
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)


def main():
    os.makedirs(config.DOWNLOAD_DIR, exist_ok=True)

    flask_thread = threading.Thread(target=start_flask, daemon=True)
    flask_thread.start()

    try:
        import webview
        webview.create_window(
            "ScholarHunt — Akademik Makale Arama",
            "http://127.0.0.1:5000",
            width=1280,
            height=820,
            min_size=(900, 600),
            text_select=True,
        )
        webview.start()
    except ImportError:
        print("=" * 50)
        print("  ScholarHunt başlatıldı!")
        print("  Tarayıcınızda açılıyor...")
        print("  http://127.0.0.1:5000")
        print("=" * 50)
        print("  (Kapatmak için Ctrl+C)")
        print()
        webbrowser.open("http://127.0.0.1:5000")
        try:
            flask_thread.join()
        except KeyboardInterrupt:
            print("\nKapatılıyor...")
            sys.exit(0)


if __name__ == "__main__":
    main()
