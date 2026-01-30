import os


class Config:
    # 気象庁API
    JMA_BASE_URL = 'https://www.jma.go.jp/bosai'
    JMA_REQUEST_TIMEOUT = 10
    JMA_RATE_LIMIT_DELAY = 0.5

    # データパス
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.join(BASE_DIR, 'data')
    HISTORICAL_DATA_DIR = os.path.join(DATA_DIR, 'historical')
    CACHE_DIR = os.path.join(DATA_DIR, 'cache')

    # 予測設定
    DEFAULT_PREDICTION_DAYS = 60
    MIN_HISTORICAL_DATA_DAYS = 180  # 最低6ヶ月
    CONFIDENCE_INTERVAL = 0.95
