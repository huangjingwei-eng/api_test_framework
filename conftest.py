import pytest
from common.requests_util import RequestUtil


@pytest.fixture  # 默认 scope="function"：每条用例一个独立实例，用例之间互不影响
def api():
    """每条用例独立的 HTTP 会话 + 变量池"""
    return RequestUtil()