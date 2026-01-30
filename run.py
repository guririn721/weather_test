"""
アプリケーション起動スクリプト
"""
from app import create_app

if __name__ == '__main__':
    app = create_app()
    # ポート8000を使用（5000はmacOSのAirPlay Receiverが使用している場合がある）
    app.run(debug=True, host='0.0.0.0', port=8000)
