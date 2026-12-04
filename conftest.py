import pytest
from common.requests_util import RequestUtil


@pytest.fixture(scope="session")
def api():
    """整个测试会话共用一个 HTTP 会话 + 变量池1"""
    return RequestUtil()