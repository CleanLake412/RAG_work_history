"""メインツールの実行ログ設定。

タスクスケジューラ経由の実行はコンソールを誰も見ないため、標準出力に加えて
ファイルにも記録する。ファイルは一定サイズでローテーションし、無期限に
肥大化しないようにする。
"""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_LOG_PATH = str(
    Path(__file__).resolve().parent.parent.parent / "logs" / "collector.log"
)


def setup_logging(log_path: str = DEFAULT_LOG_PATH) -> logging.Logger:
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("collector")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()  # 再設定(テスト等での再呼び出し)でハンドラが重複しないように

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    file_handler = RotatingFileHandler(
        log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    return logger
