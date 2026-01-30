"""
REST APIエンドポイント
"""
from flask import Blueprint, render_template, request, jsonify
from app.services.forecast_service import ForecastService
from app.models.data_fetcher import InsufficientDataError, InvalidAreaCodeError
import requests


bp = Blueprint('main', __name__)
forecast_service = ForecastService()


@bp.route('/')
def index():
    """メインページ"""
    return render_template('index.html')


@bp.route('/api/areas', methods=['GET'])
def get_areas():
    """
    地域コード一覧を取得

    Returns:
        JSON: 地域コード階層構造
    """
    try:
        areas = forecast_service.get_area_list()
        return jsonify(areas)
    except requests.RequestException as e:
        return jsonify({'error': '地域コードの取得に失敗しました'}), 500


@bp.route('/api/areas/<prefecture_code>/cities', methods=['GET'])
def get_cities(prefecture_code):
    """
    指定都道府県の市区町村一覧を取得

    Args:
        prefecture_code: 都道府県コード

    Returns:
        JSON: 市区町村リスト
    """
    try:
        areas = forecast_service.get_area_list()

        # class20sから該当する都道府県のデータを取得
        if 'class20s' in areas:
            cities = {}
            for code, data in areas['class20s'].items():
                if data.get('parent') == prefecture_code:
                    cities[code] = data

            return jsonify(cities)
        else:
            return jsonify({})

    except requests.RequestException as e:
        return jsonify({'error': '市区町村の取得に失敗しました'}), 500


@bp.route('/api/predict', methods=['POST'])
def predict():
    """
    予測実行

    Request Body:
        {
            "area_code": str,  # 地域コード
            "days": int        # 予測日数（オプション、デフォルト60）
        }

    Returns:
        JSON: 予測結果
    """
    try:
        data = request.get_json()
        area_code = data.get('area_code')
        days = data.get('days', 60)

        if not area_code:
            return jsonify({'error': '地域コードが指定されていません'}), 400

        # 予測実行
        result = forecast_service.generate_forecast(area_code, days)
        return jsonify(result)

    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404

    except InsufficientDataError as e:
        return jsonify({'error': str(e)}), 400

    except InvalidAreaCodeError as e:
        return jsonify({'error': str(e)}), 400

    except Exception as e:
        return jsonify({'error': f'予測の実行に失敗しました: {str(e)}'}), 500


@bp.route('/api/health', methods=['GET'])
def health():
    """ヘルスチェック"""
    return jsonify({'status': 'ok'})
