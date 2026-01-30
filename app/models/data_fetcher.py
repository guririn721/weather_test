"""
気象庁APIとCSVデータからのデータ取得モジュール
"""
import os
import time
from typing import Dict, Optional
from datetime import datetime, timedelta
import requests
import pandas as pd
from config import Config


class InsufficientDataError(Exception):
    """過去データが不足している場合のエラー"""
    pass


class InvalidAreaCodeError(Exception):
    """無効な地域コードの場合のエラー"""
    pass


class JMAAPIClient:
    """気象庁API（非公式）クライアント"""

    def __init__(self):
        self.base_url = Config.JMA_BASE_URL
        self.timeout = Config.JMA_REQUEST_TIMEOUT
        self.rate_limit_delay = Config.JMA_RATE_LIMIT_DELAY
        self._last_request_time = 0

    def _rate_limit(self):
        """レートリミット制御（連続リクエスト間に待機）"""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self._last_request_time = time.time()

    def _request_with_retry(self, url: str, max_retries: int = 3) -> dict:
        """
        リトライ機能付きHTTPリクエスト

        Args:
            url: リクエストURL
            max_retries: 最大リトライ回数

        Returns:
            JSONレスポンス

        Raises:
            requests.RequestException: API呼び出し失敗時
        """
        self._rate_limit()

        for attempt in range(max_retries):
            try:
                response = requests.get(url, timeout=self.timeout)
                response.raise_for_status()
                return response.json()
            except requests.RequestException as e:
                if attempt == max_retries - 1:
                    raise
                # 指数バックオフ
                wait_time = 2 ** attempt
                time.sleep(wait_time)

    def get_area_codes(self) -> Dict:
        """
        地域コード一覧を取得

        Returns:
            地域コード階層構造（offices, class20s等を含む辞書）

        Raises:
            requests.RequestException: API呼び出し失敗時
        """
        url = f"{self.base_url}/common/const/area.json"
        return self._request_with_retry(url)

    def get_forecast(self, area_code: str) -> Dict:
        """
        指定地域の天気予報を取得

        Args:
            area_code: 地域コード（例: '130000'）

        Returns:
            天気予報データ

        Raises:
            requests.RequestException: API呼び出し失敗時
            InvalidAreaCodeError: 無効な地域コード
        """
        url = f"{self.base_url}/forecast/data/forecast/{area_code}.json"
        try:
            return self._request_with_retry(url)
        except requests.HTTPError as e:
            if e.response.status_code == 404:
                raise InvalidAreaCodeError(f"地域コード {area_code} が見つかりません")
            raise

    def parse_temperature_data(self, forecast_data: Dict) -> pd.DataFrame:
        """
        気象庁JSONから気温データを抽出してDataFrame化

        Args:
            forecast_data: get_forecast()の返り値

        Returns:
            気温データのDataFrame（列: date, max_temp, min_temp）
        """
        temperatures = []

        try:
            # forecast_data[0]に天気予報データが格納されている
            time_series = forecast_data[0]['timeSeries']

            # 気温データは通常2番目のtimeSeriesに格納
            for series in time_series:
                if 'temps' in series:
                    time_defines = series['timeDefines']
                    areas = series['areas'][0]  # 最初のエリアを使用
                    temps = areas.get('temps', [])

                    for i, time_str in enumerate(time_defines):
                        if i < len(temps) and temps[i]:
                            date = datetime.fromisoformat(time_str.replace('Z', '+00:00'))
                            # 最高気温・最低気温が交互に格納されているパターンに対応
                            if i % 2 == 0 and i + 1 < len(temps):
                                temperatures.append({
                                    'date': date.date(),
                                    'max_temp': float(temps[i]) if temps[i] else None,
                                    'min_temp': float(temps[i + 1]) if temps[i + 1] else None
                                })

            return pd.DataFrame(temperatures)

        except (KeyError, IndexError, ValueError) as e:
            # パース失敗時は空のDataFrameを返す
            return pd.DataFrame(columns=['date', 'max_temp', 'min_temp'])


class HistoricalDataLoader:
    """過去の気象データCSVローダー"""

    def __init__(self):
        self.data_dir = Config.HISTORICAL_DATA_DIR

    def load_csv(self, area_code: str, start_date: Optional[datetime] = None,
                 end_date: Optional[datetime] = None) -> pd.DataFrame:
        """
        過去データCSVを読み込み

        Args:
            area_code: 地域コード
            start_date: 開始日（Noneの場合は全期間）
            end_date: 終了日（Noneの場合は全期間）

        Returns:
            過去データのDataFrame

        Raises:
            FileNotFoundError: CSVファイルが存在しない
            InsufficientDataError: データが最低要件を満たさない
        """
        csv_path = os.path.join(self.data_dir, f"{area_code}.csv")

        if not os.path.exists(csv_path):
            raise FileNotFoundError(
                f"過去データが見つかりません: {csv_path}\n"
                f"気象庁サイト（https://www.data.jma.go.jp/risk/obsdl/）から"
                f"過去1年分のデータをダウンロードして配置してください"
            )

        # CSVを読み込み
        df = pd.read_csv(csv_path, parse_dates=['日付'])
        df = df.rename(columns={
            '日付': 'date',
            '気温(℃)': 'temperature',
            '最高気温(℃)': 'max_temp',
            '最低気温(℃)': 'min_temp',
            '湿度(%)': 'humidity',
            '天気コード': 'weather_code'
        })

        # 期間でフィルタリング
        if start_date:
            df = df[df['date'] >= start_date]
        if end_date:
            df = df[df['date'] <= end_date]

        # データの完全性をチェック
        self.validate_data_completeness(df)

        # 欠損値を線形補間
        numeric_cols = ['temperature', 'max_temp', 'min_temp', 'humidity']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = df[col].interpolate(method='linear')

        return df

    def validate_data_completeness(self, df: pd.DataFrame):
        """
        データの完全性をチェック

        Args:
            df: 検証対象のDataFrame

        Raises:
            InsufficientDataError: データが最低要件を満たさない
        """
        if len(df) < Config.MIN_HISTORICAL_DATA_DAYS:
            raise InsufficientDataError(
                f"過去データが不足しています（最低{Config.MIN_HISTORICAL_DATA_DAYS}日必要、現在{len(df)}日）"
            )

        # 欠損率が20%を超える場合は警告
        for col in ['temperature', 'humidity']:
            if col in df.columns:
                missing_rate = df[col].isna().sum() / len(df)
                if missing_rate > 0.2:
                    print(f"警告: {col}の欠損率が{missing_rate*100:.1f}%です。予測精度が低下する可能性があります")
