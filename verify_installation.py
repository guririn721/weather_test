"""
インストール検証スクリプト

このスクリプトは以下を検証します:
1. 過去データCSVが正しく読み込めるか
2. 予測アルゴリズムが動作するか
3. 予測結果が妥当な範囲内か
"""
import sys
from datetime import datetime
from app.models.data_fetcher import HistoricalDataLoader
from app.models.predictor import WeatherPredictor


def main():
    print("=" * 60)
    print("天気予測アプリケーション - インストール検証")
    print("=" * 60)
    print()

    # 1. データ読み込みテスト
    print("[1/3] 過去データの読み込み...")
    try:
        loader = HistoricalDataLoader()
        data = loader.load_csv('130000')  # 東京のデータ
        print(f"✓ データ読み込み成功: {len(data)}日分")
        print(f"  期間: {data['date'].min()} ~ {data['date'].max()}")
        print()
    except Exception as e:
        print(f"✗ データ読み込み失敗: {e}")
        print()
        print("対処方法:")
        print("1. 気象庁サイトから過去1年分のデータをダウンロード")
        print("   URL: https://www.data.jma.go.jp/risk/obsdl/")
        print("2. data/historical/130000.csv として保存")
        print()
        return 1

    # 2. 予測実行テスト
    print("[2/3] 予測アルゴリズムの実行...")
    try:
        predictor = WeatherPredictor(data)

        # 気温予測
        temp_pred = predictor.predict_temperature(days_ahead=7)
        print(f"✓ 気温予測成功: {len(temp_pred)}日分")

        # 湿度予測
        humid_pred = predictor.predict_humidity(days_ahead=7, temperature_predictions=temp_pred)
        print(f"✓ 湿度予測成功: {len(humid_pred)}日分")

        # 天気予測
        weather_pred = predictor.predict_weather(days_ahead=7)
        print(f"✓ 天気予測成功: {len(weather_pred)}日分")
        print()
    except Exception as e:
        print(f"✗ 予測実行失敗: {e}")
        return 1

    # 3. 予測結果の表示
    print("[3/3] 予測結果のサンプル（今後7日間）")
    print("-" * 60)
    print(f"{'日付':<12} {'気温(℃)':<10} {'湿度(%)':<10} {'天気':<10}")
    print("-" * 60)

    weather_names = {
        101: '晴れ',
        200: '曇り',
        300: '雨',
        400: '雪'
    }

    for i in range(7):
        date = temp_pred.iloc[i]['date']
        temp = temp_pred.iloc[i]['temperature']
        humidity = humid_pred.iloc[i]['humidity']
        weather = weather_names.get(weather_pred.iloc[i]['weather_code'], '不明')

        print(f"{date}  {temp:>6.1f}     {humidity:>6.1f}     {weather}")

    print("-" * 60)
    print()

    # 妥当性チェック
    print("[妥当性チェック]")
    avg_temp = temp_pred['temperature'].mean()
    avg_humidity = humid_pred['humidity'].mean()

    checks_passed = True

    # 気温チェック（-50℃～50℃）
    if -50 <= avg_temp <= 50:
        print(f"✓ 気温の範囲が妥当: 平均 {avg_temp:.1f}℃")
    else:
        print(f"✗ 気温が異常: 平均 {avg_temp:.1f}℃")
        checks_passed = False

    # 湿度チェック（0～100%）
    if 0 <= avg_humidity <= 100:
        print(f"✓ 湿度の範囲が妥当: 平均 {avg_humidity:.1f}%")
    else:
        print(f"✗ 湿度が異常: 平均 {avg_humidity:.1f}%")
        checks_passed = False

    # 信頼区間チェック
    valid_intervals = all(
        row['lower_bound'] <= row['temperature'] <= row['upper_bound']
        for _, row in temp_pred.iterrows()
    )
    if valid_intervals:
        print("✓ 信頼区間が正しく計算されている")
    else:
        print("✗ 信頼区間に問題がある")
        checks_passed = False

    print()

    if checks_passed:
        print("=" * 60)
        print("✓ すべてのチェックが成功しました！")
        print()
        print("次のステップ:")
        print("  python run.py")
        print("  -> http://localhost:5000 にアクセス")
        print("=" * 60)
        return 0
    else:
        print("=" * 60)
        print("✗ 一部のチェックが失敗しました")
        print("=" * 60)
        return 1


if __name__ == '__main__':
    sys.exit(main())
