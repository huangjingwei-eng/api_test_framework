import allure
from common.assert_util import do_validate
from common.logger import logger



def run_case(case: dict, api):
    """
    case 结构:
    {
      "name": "登录成功",
      "request": {"method": "post", "url": "/api/login", "json": {...}},
      "extract": {"token": "$.data.token"},
      "validate": [{"eq": ["status_code", 200]}, ...]
    }
    """
    name = case.get("name", "未命名用例")
    request_data = case["request"]
    method = request_data.pop("method")
    url = request_data.pop("url")

    with allure.step(f"用例：{name}"):
        # 1) 请求
        with allure.step(f"请求 {method.upper()} {url}"):
            resp = api.request(method, url, **request_data)
            allure.attach(
                resp.text, "响应内容",
                allure.attachment_type.JSON if _is_json(resp) else allure.attachment_type.TEXT
            )

        # 2) 提取
        if case.get("extract"):
            with allure.step("提取响应变量"):
                api.extract(resp, case["extract"])

        # 3) 断言
        if case.get("validate"):
            with allure.step("断言校验"):
                do_validate(resp, case["validate"])

        logger.info(f"✅ 用例通过: {name}")


def _is_json(resp):
    try:
        resp.json()
        return True
    except Exception:
        return False