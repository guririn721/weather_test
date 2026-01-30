"""
予測サービス統合層
"""
from typing import Dict
from datetime import datetime
from app.models.data_fetcher import JMAAPIClient, HistoricalDataLoader
from app.models.predictor import WeatherPredictor


class ForecastService:
    """予測実行のオーケストレーションサービス"""

    def __init__(self):
        self.api_client = JMAAPIClient()
        self.data_loader = HistoricalDataLoader()

    def generate_forecast(self, area_code: str, days_ahead: int = 60) -> Dict:
        """
        予測実行の流れ:
        1. 気象庁APIから最新の7日間予報を取得
        2. 過去データをCSVから読み込み（過去1年分）
        3. WeatherPredictorで60日先まで予測
        4. 結果を統合して返却

        Args:
            area_code: 地域コード
            days_ahead: 予測日数

        Returns:
            予測結果の辞書
            {
                'area_code': str,
                'generated_at': str,
                'temperature': List[Dict],
                'humidity': List[Dict],
                'weather': List[Dict]
            }
        """
        # 1. 過去データを読み込み
        historical_data = self.data_loader.load_csv(area_code)

        # 2. 予測器を初期化
        predictor = WeatherPredictor(historical_data)

        # 3. 各項目を予測
        temperature_predictions = predictor.predict_temperature(days_ahead)
        humidity_predictions = predictor.predict_humidity(
            days_ahead,
            temperature_predictions=temperature_predictions
        )
        weather_predictions = predictor.predict_weather(days_ahead)

        # 4. 結果を整形
        return {
            'area_code': area_code,
            'generated_at': datetime.now().isoformat(),
            'temperature': temperature_predictions.to_dict('records'),
            'humidity': humidity_predictions.to_dict('records'),
            'weather': weather_predictions.to_dict('records')
        }

    def get_area_list(self) -> Dict:
        """
        地域コード一覧を取得

        Returns:
            地域コード階層構造
        """
        return self.api_client.get_area_codes()
