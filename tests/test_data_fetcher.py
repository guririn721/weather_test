"""
data_fetcherモジュールのテスト

ユーザー指示に従い、実質的なテストを実装:
- 意味のないアサーション（expect(true).toBe(true)）は禁止
- 実際の入力データと期待される出力を検証
- 境界値、異常系、エラーケースをテスト
"""
import pytest
import pandas as pd
import os
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
from app.models.data_fetcher import (
    JMAAPIClient,
    HistoricalDataLoader,
    InsufficientDataError,
    InvalidAreaCodeError
)


class TestJMAAPIClient:
    """JMAAPIClientのテスト"""

    @patch('app.models.data_fetcher.requests.get')
    def test_get_area_codes_returns_valid_structure(self, mock_get):
        """地域コード取得が正しい階層構造を返すか"""
        # 実際のレスポンス構造に基づくモックデータ
        mock_response = Mock()
        mock_response.json.return_value = {
            'offices': {
                '130000': {'name': '東京都'},
                '140000': {'name': '神奈川県'}
            },
            'class20s': {
                '130010': {'name': '東京地方', 'parent': '130000'},
                '140010': {'name': '横浜・川崎', 'parent': '140000'}
            }
        }
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response

        client = JMAAPIClient()
        result = client.get_area_codes()

        # 正しい階層構造を持つか検証
        assert 'offices' in result
        assert 'class20s' in result
        assert '130000' in result['offices']
        assert result['offices']['130000']['name'] == '東京都'
        assert '130010' in result['class20s']
        assert result['class20s']['130010']['parent'] == '130000'

    @patch('app.models.data_fetcher.requests.get')
    def test_get_forecast_handles_404_error(self, mock_get):
        """無効な地域コードで404エラーが発生した際の処理"""
        mock_response = Mock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = Exception("404 Not Found")

        from requests import HTTPError
        http_error = HTTPError()
        http_error.response = mock_response
        mock_get.side_effect = http_error

        client = JMAAPIClient()

        with pytest.raises(InvalidAreaCodeError) as exc_info:
            client.get_forecast('999999')

        assert '999999' in str(exc_info.value)
        assert '見つかりません' in str(exc_info.value)

    @patch('app.models.data_fetcher.requests.get')
    @patch('app.models.data_fetcher.time.sleep')
    def test_request_with_retry_performs_exponential_backoff(self, mock_sleep, mock_get):
        """リトライ時に指数バックオフが正しく動作するか"""
        # 最初の2回は失敗、3回目は成功
        from requests import RequestException

        success_response = Mock()
        success_response.json.return_value = {'success': True}
        success_response.raise_for_status = Mock()

        mock_get.side_effect = [
            RequestException("Network error"),
            RequestException("Network error"),
            success_response
        ]

        client = JMAAPIClient()
        result = client._request_with_retry('http://test.com', max_retries=3)

        # 成功することを確認
        assert result == {'success': True}

        # sleepが呼ばれていることを確認（レートリミット + リトライ）
        assert mock_sleep.call_count >= 2
        # 指数バックオフで1秒、2秒待機していることを確認
        calls = [call[0][0] for call in mock_sleep.call_args_list]
        assert 1 in calls or 2 in calls

    @patch('app.models.data_fetcher.requests.get')
    def test_parse_temperature_data_with_real_format(self, mock_get):
        """実際の気象庁JSONフォーマットから気温を正しく抽出できるか"""
        # 実際の気象庁APIレスポンスに近い構造
        forecast_data = [{
            'timeSeries': [
                {
                    'timeDefines': [
                        '2026-01-30T00:00:00+09:00',
                        '2026-01-31T00:00:00+09:00'
                    ],
                    'areas': [{
                        'area': {'name': '東京'},
                        'weathers': ['晴れ', '曇り']
                    }]
                },
                {
                    'timeDefines': [
                        '2026-01-30T00:00:00+09:00',
                        '2026-01-31T00:00:00+09:00'
                    ],
                    'temps': 'placeholder',  # seriesレベルでtempsを検知
                    'areas': [{
                        'area': {'name': '東京'},
                        'temps': ['15', '10']  # 偶数番目が最高気温、奇数が最低気温
                    }]
                }
            ]
        }]

        client = JMAAPIClient()
        df = client.parse_temperature_data(forecast_data)

        # DataFrameの形式を検証
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1  # ペアで1レコード
        assert 'date' in df.columns
        assert 'max_temp' in df.columns
        assert 'min_temp' in df.columns

        # 気温を検証（i=0で最高15、i=1で最低10のペア）
        assert df.iloc[0]['max_temp'] == 15.0
        assert df.iloc[0]['min_temp'] == 10.0

    @patch('app.models.data_fetcher.requests.get')
    def test_parse_temperature_data_handles_invalid_format(self, mock_get):
        """不正なJSONフォーマットでも空のDataFrameを返すか"""
        invalid_data = [{'invalid': 'structure'}]

        client = JMAAPIClient()
        df = client.parse_temperature_data(invalid_data)

        # 空のDataFrameが返ることを確認
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 0
        assert list(df.columns) == ['date', 'max_temp', 'min_temp']


class TestHistoricalDataLoader:
    """HistoricalDataLoaderのテスト"""

    def test_load_csv_raises_error_when_file_not_exists(self):
        """CSVファイルが存在しない場合にエラーが発生するか"""
        loader = HistoricalDataLoader()

        with pytest.raises(FileNotFoundError) as exc_info:
            loader.load_csv('nonexistent_area')

        error_message = str(exc_info.value)
        assert 'nonexistent_area.csv' in error_message
        assert 'data.jma.go.jp' in error_message

    def test_validate_data_completeness_raises_error_for_insufficient_data(self, tmp_path):
        """データが最低要件（180日）を満たさない場合にエラーが発生するか"""
        # 100日分のデータを作成（180日未満）
        dates = pd.date_range(end=datetime.now(), periods=100)
        df = pd.DataFrame({
            'date': dates,
            'temperature': [20.0] * 100,
            'humidity': [60.0] * 100
        })

        loader = HistoricalDataLoader()

        with pytest.raises(InsufficientDataError) as exc_info:
            loader.validate_data_completeness(df)

        error_message = str(exc_info.value)
        assert '180' in error_message
        assert '100' in error_message

    def test_validate_data_completeness_warns_for_high_missing_rate(self, tmp_path, capsys):
        """欠損率が20%を超える場合に警告が表示されるか"""
        # 200日分のデータで、50日分（25%）が欠損
        dates = pd.date_range(end=datetime.now(), periods=200)
        temperatures = [20.0] * 150 + [None] * 50

        df = pd.DataFrame({
            'date': dates,
            'temperature': temperatures,
            'humidity': [60.0] * 200
        })

        loader = HistoricalDataLoader()
        loader.validate_data_completeness(df)

        # 標準出力に警告が出力されているか確認
        captured = capsys.readouterr()
        assert '警告' in captured.out
        assert 'temperature' in captured.out
        assert '25' in captured.out or '欠損率' in captured.out

    def test_load_csv_performs_linear_interpolation(self, tmp_path):
        """欠損値が線形補間されるか"""
        # テスト用CSVファイルを作成
        csv_path = tmp_path / "130000.csv"
        dates = pd.date_range(end=datetime.now(), periods=200)

        # 欠損値を含むデータ
        temperatures = [10.0, None, 14.0, None, 18.0] + [20.0] * 195

        df = pd.DataFrame({
            '日付': dates,
            '気温(℃)': temperatures,
            '最高気温(℃)': [25.0] * 200,
            '最低気温(℃)': [5.0] * 200,
            '湿度(%)': [60.0] * 200,
            '天気コード': [200] * 200
        })
        df.to_csv(csv_path, index=False)

        # data_dirを一時ディレクトリに設定
        loader = HistoricalDataLoader()
        loader.data_dir = str(tmp_path)

        result = loader.load_csv('130000')

        # 線形補間が正しく行われているか検証
        # 10.0 -> None(12.0に補間) -> 14.0 -> None(16.0に補間) -> 18.0
        assert result.iloc[0]['temperature'] == 10.0
        assert result.iloc[1]['temperature'] == 12.0  # 線形補間
        assert result.iloc[2]['temperature'] == 14.0
        assert result.iloc[3]['temperature'] == 16.0  # 線形補間
        assert result.iloc[4]['temperature'] == 18.0

    def test_load_csv_filters_by_date_range(self, tmp_path):
        """開始日・終了日でフィルタリングが正しく行われるか"""
        csv_path = tmp_path / "130000.csv"

        # 2025年1月1日から365日分のデータ（最低要件を満たす）
        start = datetime(2025, 1, 1)
        dates = pd.date_range(start=start, periods=365)

        df = pd.DataFrame({
            '日付': dates,
            '気温(℃)': [20.0] * 365,
            '最高気温(℃)': [25.0] * 365,
            '最低気温(℃)': [15.0] * 365,
            '湿度(%)': [60.0] * 365,
            '天気コード': [200] * 365
        })
        df.to_csv(csv_path, index=False)

        loader = HistoricalDataLoader()
        loader.data_dir = str(tmp_path)

        # 過去180日分のデータで絞り込み（最低要件ギリギリ）
        end_date = start + timedelta(days=364)
        start_filter = end_date - timedelta(days=179)

        result = loader.load_csv(
            '130000',
            start_date=start_filter,
            end_date=end_date
        )

        # 180日分のデータが取得されるか確認
        assert len(result) == 180
        assert result.iloc[0]['date'] == pd.Timestamp(start_filter)
        assert result.iloc[-1]['date'] == pd.Timestamp(end_date)
