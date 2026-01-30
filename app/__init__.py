from flask import Flask
import os


def create_app():
    """Flaskアプリケーションのファクトリー関数"""
    # プロジェクトルートのパスを取得
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # templatesとstaticのパスを明示的に指定
    app = Flask(__name__,
                template_folder=os.path.join(root_dir, 'templates'),
                static_folder=os.path.join(root_dir, 'static'))

    app.config.from_object('config.Config')

    # ルートの登録
    from app import routes
    app.register_blueprint(routes.bp)

    return app
