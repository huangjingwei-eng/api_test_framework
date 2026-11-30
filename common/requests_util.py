import re
import requests
from jsonpath_ng.ext import parse as jsonpath_parse

from config.settings import Config
from common.logger import logger

# 匹配 ${xxx}
VAR_PATTERN = re.compile(r"\$\{(\w+)\}")


class RequestUtil:
    def __init__(self):
        self.session = requests.Session()
        self.variables = {}   # 全局变量池，用例间共享

    # ---------- 变量替换 ----------例如使用全局变量池中的值替换入参中的'${token}'
    def _replace(self, obj):
        if isinstance(obj, dict):
            return {k: self._replace(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._replace(i) for i in obj]
        if isinstance(obj, str):
            return VAR_PATTERN.sub(
                lambda m: str(self.variables.get(m.group(1), m.group(0))), obj
            )
        return obj

    # ---------- 发请求 ----------
    def request(self, method, url, **kwargs):
        #判断入参是否是完整url
        if not url.startswith("http"):
            url = Config.BASE_URL.rstrip("/") + "/" + url.lstrip("/") #去掉配置文件的url的最后一个/与入参的路径的前面的/，确保拼接的url正确

        #变量处理，把入参中类似'${token}'替换成全局变量中的值
        kwargs = self._replace(kwargs)
        #参数中添加超时时间
        kwargs.setdefault("timeout", Config.TIME_OUT)

        logger.info(f"→ 请求 {method.upper()} {url}")
        logger.info(f"  参数: {kwargs}")
        #发送请求
        resp = self.session.request(method, url, **kwargs)

        logger.info(f"← 响应 [{resp.status_code}] {resp.text[:1000]}")
        return resp

    # ---------- 提取变量 ----------
    def extract(self, resp, extract_rules: dict):
        """
        extract_rules 形如:
            token: $.data.token
            user_id: $.data.id
        """
        if not extract_rules:
            return
        try:
            resp_body = resp.json()
        except Exception:
            resp_body = {}

        for key, expr in extract_rules.items():
            match = jsonpath_parse(expr).find(resp_body)
            value = match[0].value if match else None
            self.variables[key] = value
            logger.info(f"  提取变量 {key} = {value}")