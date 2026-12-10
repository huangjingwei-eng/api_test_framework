import random
import re
import time
import uuid

import requests
from jsonpath_ng.ext import parse as jsonpath_parse

from config.settings import Config
from common.logger import logger

# 匹配 ${xxx}
VAR_PATTERN = re.compile(r"\$\{(\w+)\}")


class RequestUtil:
    def __init__(self):
        self.session = requests.Session()
        # 变量池：每条用例一个独立实例（function 作用域 fixture），变量用例内封闭
        self.variables = {
            # 内置变量：并行执行时用于生成唯一测试数据，避免造数冲突
            "timestamp": int(time.time()),
            "random_str": uuid.uuid4().hex[:8],
        }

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
        #变量处理：url 和入参中的 ${xxx} 都替换成变量池中的值（如 /produtos/${produto_id}）
        url = self._replace(url)

        #判断入参是否是完整url
        if not url.startswith("http"):
            url = Config.BASE_URL.rstrip("/") + "/" + url.lstrip("/") #去掉配置文件的url的最后一个/与入参的路径的前面的/，确保拼接的url正确

        kwargs = self._replace(kwargs)
        #参数中添加超时时间
        kwargs.setdefault("timeout", Config.TIME_OUT)

        logger.info(f"→ 请求 {method.upper()} {url}")
        logger.info(f"  参数: {kwargs}")

        #发送请求；命中限流状态码时自动退避重试（配置见 config/settings.py）
        max_retries = Config.RETRY_TIMES
        for attempt in range(max_retries + 1):
            resp = self.session.request(method, url, **kwargs)
            if resp.status_code not in Config.RETRY_STATUS_CODES or attempt >= max_retries:
                break
            delay = self._retry_delay(resp, attempt)
            logger.warning(
                f"  命中限流状态码 [{resp.status_code}]，{delay:.1f}s 后重试（{attempt + 1}/{max_retries}）"
            )
            time.sleep(delay)

        logger.info(f"← 响应 [{resp.status_code}] {resp.text[:1000]}")
        return resp

    @staticmethod
    def _retry_delay(resp, attempt):
        """优先使用 Retry-After 响应头；否则指数退避 + 随机抖动（避免多 worker 同时重试）"""
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                return float(retry_after)
            except ValueError:
                pass
        return Config.RETRY_BACKOFF_BASE * (2 ** attempt) + random.uniform(0, 0.5)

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