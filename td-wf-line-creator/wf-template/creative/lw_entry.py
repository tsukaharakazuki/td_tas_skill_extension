"""Entry shim for this creative folder. Finds the project root (the folder with common/line_send.py) and delegates."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _root():
    for start in (HERE, os.getcwd()):
        d = os.path.abspath(start)
        for _ in range(6):
            if os.path.isfile(os.path.join(d, "common", "line_send.py")):
                return d
            d = os.path.dirname(d)
    raise RuntimeError("common/line_send.py が見つかりません。プロジェクト構成を確認してください")


sys.path.insert(0, _root())

from common import line_richmenu, line_send  # noqa: E402


def send(run_mode, creative_id, lw, session_id="", attempt_id="", session_time=""):
    return line_send.send(run_mode, creative_id, lw, HERE, session_id, attempt_id, session_time)


def richmenu(run_mode, creative_id, lw, lw_action="link", link_method="connector", session_id=""):
    return line_richmenu.prepare(run_mode, creative_id, lw, HERE, link_method, lw_action, session_id)
