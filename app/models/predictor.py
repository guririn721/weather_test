"""
統計的予測アルゴリズムモジュール
"""
from typing import Dict, Tuple
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from config import Config


class WeatherPredictor:
    """
    統計的手法による天気予測クラス

    気温、湿度、天気を予測する。
    - 気温: 季節性分解 + トレンド分析
    - 湿度: 季節平均 + 気温相関
    - 天気: マルコフ連鎖（状態遷移確率）
    """

    def __init__(self, historical_data: pd.DataFrame):
        """
        Args:
            historical_data: 過去データのDataFrame
                必須カラム: date, temperature, humidity, weather_code
        """
        self.data = historical_data.copy()
        self.data['date'] = pd.to_datetime(self.data['date'])
        self.data = self.data.sort_values('date')

        # 日次インデックス（1-366）を追加
        self.data['day_of_year'] = self.data['date'].dt.dayofyear

        # 季節性パターンを事前計算
        self._seasonal_temp = self._extract_seasonal_pattern('temperature')
        self._seasonal_humidity = self._extract_seasonal_pattern('humidity')

    def _extract_seasonal_pattern(self, column: str) -> pd.Series:
        """
        季節性パターンを抽出（各日の過去平均値）

        Args:
            column: 対象カラム名

        Returns:
            日次インデックス（1-366）と平均値のSeries
        """
        return self.data.groupby('day_of_year')[column].mean()

    def _calculate_trend(self, column: str, window: int = 30) -> Tuple[float, float]:
        """
        直近データからトレンドを計算（線形回帰）

        Args:
            column: 対象カラム名
            window: 使用する直近日数

        Returns:
            (傾き, 切片)のタプル
        """
        recent_data = self.data.tail(window).copy()
        if len(recent_data) < 2:
            return 0.0, 0.0

        # 日数を数値化（最古の日を0とする）
        recent_data['days_since_start'] = (
            (recent_data['date'] - recent_data['date'].min()).dt.days
        )

        X = recent_data[['days_since_start']].values
        y = recent_data[column].values

        # 欠損値を除外
        mask = ~np.isnan(y)
        if mask.sum() < 2:
            return 0.0, 0.0

        model = LinearRegression()
        model.fit(X[mask], y[mask])

        return model.coef_[0], model.intercept_

    def predict_temperature(self, days_ahead: int = 60) -> pd.DataFrame:
        """
        気温予測

        手法:
        1. 過去データから季節パターン（365日分の日平均）を抽出
        2. 直近30日のトレンド（線形回帰）を算出
        3. 予測値 = 季節平均 + トレンド調整
        4. 信頼区間 = 標準偏差から±1.96σ（95%信頼区間）

        Args:
            days_ahead: 予測する日数

        Returns:
            予測結果のDataFrame
            カラム: date, temperature, lower_bound, upper_bound
        """
        last_date = self.data['date'].max()
        trend_slope, trend_intercept = self._calculate_trend('temperature')

        predictions = []
        std_dev = self.data['temperature'].std()
        z_score = 1.96  # 95%信頼区間

        for day in range(1, days_ahead + 1):
            target_date = last_date + timedelta(days=day)
            day_of_year = target_date.dayofyear

            # 季節平均を取得（うるう年対応）
            if day_of_year in self._seasonal_temp.index:
                seasonal_avg = self._seasonal_temp[day_of_year]
            else:
                # うるう年の2/29など存在しない場合は前後の平均
                seasonal_avg = self._seasonal_temp.mean()

            # トレンド調整
            trend_adjustment = trend_slope * day
            predicted_temp = seasonal_avg + trend_adjustment

            # 信頼区間
            lower_bound = predicted_temp - z_score * std_dev
            upper_bound = predicted_temp + z_score * std_dev

            predictions.append({
                'date': target_date.date(),
                'temperature': round(predicted_temp, 1),
                'lower_bound': round(lower_bound, 1),
                'upper_bound': round(upper_bound, 1)
            })

        return pd.DataFrame(predictions)

    def predict_humidity(self, days_ahead: int = 60,
                        temperature_predictions: pd.DataFrame = None) -> pd.DataFrame:
        """
        湿度予測

        手法:
        - 気温との相関を考慮
        - 季節平均湿度を基準に予測

        Args:
            days_ahead: 予測する日数
            temperature_predictions: 気温予測結果（Noneの場合は相関を考慮しない）

        Returns:
            予測結果のDataFrame
            カラム: date, humidity, lower_bound, upper_bound
        """
        last_date = self.data['date'].max()

        # 気温-湿度の相関係数を算出
        correlation = self.data['temperature'].corr(self.data['humidity'])

        predictions = []
        std_dev = self.data['humidity'].std()
        z_score = 1.96

        # 過去の平均気温（相関調整用）
        avg_temp = self.data['temperature'].mean()

        for day in range(1, days_ahead + 1):
            target_date = last_date + timedelta(days=day)
            day_of_year = target_date.dayofyear

            # 季節平均湿度
            if day_of_year in self._seasonal_humidity.index:
                seasonal_avg = self._seasonal_humidity[day_of_year]
            else:
                seasonal_avg = self._seasonal_humidity.mean()

            predicted_humidity = seasonal_avg

            # 気温予測がある場合は相関を考慮
            if temperature_predictions is not None and day - 1 < len(temperature_predictions):
                predicted_temp = temperature_predictions.iloc[day - 1]['temperature']
                temp_deviation = predicted_temp - avg_temp
                predicted_humidity += temp_deviation * correlation

            # 湿度は0-100%の範囲に制限
            predicted_humidity = max(0, min(100, predicted_humidity))

            lower_bound = max(0, predicted_humidity - z_score * std_dev)
            upper_bound = min(100, predicted_humidity + z_score * std_dev)

            predictions.append({
                'date': target_date.date(),
                'humidity': round(predicted_humidity, 1),
                'lower_bound': round(lower_bound, 1),
                'upper_bound': round(upper_bound, 1)
            })

        return pd.DataFrame(predictions)

    def predict_weather(self, days_ahead: int = 60) -> pd.DataFrame:
        """
        天気予測（確率的アプローチ）

        手法:
        1. 過去データから天気状態の遷移確率を計算（マルコフ連鎖）
        2. 最も確率の高い天気を予測

        Args:
            days_ahead: 予測する日数

        Returns:
            予測結果のDataFrame
            カラム: date, weather_code, weather_name, probability
        """
        # 天気コードから状態名へのマッピング
        weather_mapping = {
            100: '晴れ', 101: '晴れ', 102: '晴れ',
            200: '曇り', 201: '曇り', 202: '曇り',
            300: '雨', 301: '雨', 302: '雨',
            400: '雪', 401: '雪', 402: '雪'
        }

        # 状態を簡略化（晴れ、曇り、雨、雪）
        def simplify_weather(code):
            if pd.isna(code):
                return None
            code = int(code)
            if code < 200:
                return 'sunny'
            elif code < 300:
                return 'cloudy'
            elif code < 400:
                return 'rainy'
            else:
                return 'snowy'

        self.data['weather_state'] = self.data['weather_code'].apply(simplify_weather)

        # 遷移確率行列を構築
        transition_matrix = self._build_transition_matrix()

        # 最終日の天気状態
        last_weather = self.data['weather_state'].iloc[-1]
        if pd.isna(last_weather):
            last_weather = 'cloudy'  # デフォルト

        predictions = []
        last_date = self.data['date'].max()
        current_state = last_weather

        for day in range(1, days_ahead + 1):
            target_date = last_date + timedelta(days=day)

            # 次の状態を確率的に決定（最も確率の高い状態）
            if current_state in transition_matrix.index:
                probabilities = transition_matrix.loc[current_state]
                next_state = probabilities.idxmax()
                probability = probabilities.max()
            else:
                # データがない場合はデフォルト
                next_state = 'cloudy'
                probability = 0.5

            # 状態から天気コードに変換
            state_to_code = {
                'sunny': 101,
                'cloudy': 200,
                'rainy': 300,
                'snowy': 400
            }
            weather_code = state_to_code.get(next_state, 200)

            predictions.append({
                'date': target_date.date(),
                'weather_code': weather_code,
                'weather_name': weather_mapping.get(weather_code, '曇り'),
                'probability': round(probability, 2)
            })

            current_state = next_state

        return pd.DataFrame(predictions)

    def _build_transition_matrix(self) -> pd.DataFrame:
        """
        天気状態の遷移確率行列を構築

        Returns:
            遷移確率行列（行=今日の天気、列=明日の天気）
        """
        states = ['sunny', 'cloudy', 'rainy', 'snowy']

        # 遷移カウント行列を初期化
        transition_counts = pd.DataFrame(0, index=states, columns=states)

        # 連続する2日間の天気をカウント
        for i in range(len(self.data) - 1):
            current = self.data['weather_state'].iloc[i]
            next_state = self.data['weather_state'].iloc[i + 1]

            if pd.notna(current) and pd.notna(next_state):
                transition_counts.loc[current, next_state] += 1

        # 確率に変換（行の合計で正規化）
        transition_matrix = transition_counts.div(transition_counts.sum(axis=1), axis=0)

        # ゼロ除算対策（データがない状態は均等分布）
        transition_matrix = transition_matrix.fillna(0.25)

        return transition_matrix
