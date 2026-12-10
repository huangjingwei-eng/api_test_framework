import allure
from common import step_cache
from common.assert_util import do_validate
from common.logger import logger


def run_case(case: dict, api):
    """
    case 结构:
    {
      "name": "用例名",
      "setup": [                       # 可选：前置依赖步骤，按顺序执行
        {"name": "登录", "request": {...}, "extract": {...}, "validate": [...]}
      ],
      "request": {"method": "post", "url": "/api/login", "json": {...}},
      "extract": {"token": "$.data.token"},
      "validate": [{"eq": ["status_code", 200]}, ...]
    }
    setup 步骤与主请求共用同一套 request/extract/validate 逻辑，
    提取的变量写入本用例自己的变量池，供后续步骤 ${xxx} 引用。

    步骤可选的 cache 字段（用于登录等受限的依赖接口）:
      cache: login      # 缓存键；整个测试运行期间跨 worker 只真正执行一次
      cache_ttl: 600    # 可选；缓存有效期（秒），默认按 JWT exp 推算或 600 秒
    """
    name = case.get("name", "未命名用例")

    with allure.step(f"用例：{name}"):
        # 0) 前置依赖：在用例自己的上下文（变量池）里执行
        for step in case.get("setup", []):
            _run_step(step, api, step_type="setup")

        # 1) 主请求
        _run_step(case, api, step_type="main")

        logger.info(f"✅ 用例通过: {name}")


def _run_step(step: dict, api, step_type: str):
    """执行一个步骤（setup 步骤与主请求共用同一逻辑；cache 一般只用于 setup）"""
    name = step.get("name", "未命名步骤")
    cache_key = step.get("cache")

    # 1) 先无锁读一次缓存。绝大多数用例走到这里就命中并返回了：
    #    直接把缓存里的变量（如 token）注入本用例的变量池，跳过请求和断言。
    #    无锁读取很便宜，不必为此抢锁。
    if cache_key and _use_cache(cache_key, api, name, step_type):
        return

    request_data = dict(step["request"])  # 拷贝再 pop，避免修改原始用例数据（YAML 锚点会共享同一对象）
    method = request_data.pop("method")
    url = request_data.pop("url")

    if cache_key:
        # 2) 缓存未命中，准备真正执行（典型场景：第一个跑到登录步骤的 worker）。
        #    不能直接发请求！否则多个 worker 会同时登录：触发限流，
        #    或在"单账号单会话"下互相踢掉对方的 token。
        #    正确做法：先抢跨进程文件锁，拿到锁后再查一次缓存——
        #    · 先抢到锁的 worker：二次检查仍未命中，由它真正执行登录并写缓存；
        #    · 后拿到锁的 worker：二次检查发现缓存已就绪，直接复用，不再登录。
        #    这样无论多少个 worker 并发，整个运行期间登录只发生一次。
        with step_cache.lock(cache_key):
            if _use_cache(cache_key, api, name, step_type):  # 锁内二次检查：可能已被其他 worker 写好
                return
            with allure.step(f"[{step_type}] {name} {method.upper()} {url}"):
                _send(step, api, method, url, request_data)
                # 注意顺序：_send 内部先 request → extract → validate，
                # 断言通过后才写缓存，依赖失败（如登录返回非 200）不会污染缓存。
                _store_cache(cache_key, step, api)
        return

    # 3) 普通步骤
    with allure.step(f"[{step_type}] {name} {method.upper()} {url}"):
        _send(step, api, method, url, request_data)


def _send(step, api, method, url, request_data):
    """发请求 → 提取 → 断言"""
    resp = api.request(method, url, **request_data)
    allure.attach(
        resp.text, "响应内容",
        allure.attachment_type.JSON if _is_json(resp) else allure.attachment_type.TEXT
    )

    if step.get("extract"):
        with allure.step("提取响应变量"):
            api.extract(resp, step["extract"])

    if step.get("validate"):
        with allure.step("断言校验"):
            do_validate(resp, step["validate"])


def _use_cache(cache_key, api, name, step_type):
    """尝试使用缓存：命中则把缓存变量注入当前用例的变量池，返回 True。

    注入后效果与真正执行登录完全一样——后续步骤里的 ${token} 能正常替换，
    区别只是变量来自缓存文件，而不是本次请求的响应。
    """
    cached = step_cache.get(cache_key)
    if cached is None:
        return False
    with allure.step(f"[{step_type}] {name}（命中步骤缓存 {cache_key}）"):
        api.variables.update(cached)
        logger.info(f"  命中步骤缓存 [{cache_key}]，注入变量: {cached}")
    return True


def _store_cache(cache_key, step, api):
    """把本步骤 extract 声明的变量（如 token）写入缓存，供其他用例/worker 复用。

    只缓存 extract 明确声明的变量，不缓存整个变量池——
    避免把用例的私有变量扩散出去，破坏用例间隔离。
    """
    keys = list((step.get("extract") or {}).keys())
    if not keys:
        logger.warning(f"  步骤 [{cache_key}] 声明了 cache 但没有 extract，缓存不生效")
        return
    values = {k: api.variables.get(k) for k in keys}
    step_cache.put(cache_key, values, ttl=step.get("cache_ttl"))


def _is_json(resp):
    try:
        resp.json()
        return True
    except Exception:
        return False
