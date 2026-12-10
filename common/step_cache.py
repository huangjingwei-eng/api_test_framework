"""setup 步骤的跨进程缓存。

【解决什么问题】
登录这类"依赖"接口可能有调用限制：
  1. 频率/并发限流：每分钟最多 N 次，超出返回 429；
  2. 单账号单会话：新登录会让旧 token 失效。
如果每条用例各自登录一次，并行执行时就会触发限流，或互相把对方的 token 踢下线。

【怎么解决】
setup 步骤声明 cache: <键> 后，整个测试运行期间（所有 pytest-xdist worker 进程合计）
该步骤只真正执行一次，其余用例直接复用缓存中提取的变量（如 token）。

【并发场景下的完整流程】（以 worker A、B 同时跑到登录步骤为例）

    worker A                              worker B
    ─────────                              ─────────
    ① 读缓存 → 没有
    ② 抢文件锁（独占）
    ③ 再读缓存 → 仍然没有（锁内二次检查）
    ④ 发登录请求 → 拿到 token
    ⑤ 写缓存文件 → 释放锁
                                           ⑥ 抢到锁
                                           ⑦ 再读缓存 → 命中！
                                           ⑧ 注入 token，跳过请求
    继续执行用例                            继续执行用例

  关键在第 ③/⑦ 步的"锁内二次检查"：B 等锁期间 A 已经写好缓存，
  B 拿到锁后发现缓存已就绪，直接复用——全程只登录一次。
  这正是同时解决"限流"和"单会话互踢"的原因。

【缓存什么时候失效】
写入时计算过期时间（expires_at），优先级：
  显式 cache_ttl（YAML 里写的秒数）> 从 JWT 的 exp 字段推算（提前 60 秒）> 默认 600 秒。
过期后下一个用例会重新登录并覆盖缓存，长时运行不会拿着过期 token 去请求。

【并发安全细节】
- 文件锁：fcntl.flock 进程级独占；持锁进程异常退出时操作系统自动释放，不会永久死锁；
- 原子写入：先写 .tmp 临时文件，再 os.replace 原子替换，读端永远读到完整内容。

注意：依赖 fcntl 文件锁，适用于 macOS / Linux（本项目本地与 Jenkins 的运行时环境）。
"""
import base64
import contextlib
import json
import os
import time

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows 没有 fcntl 模块
    fcntl = None

from config.settings import Config
from common.logger import logger

DEFAULT_TTL = 600       # 默认缓存有效期（秒）
EXP_MARGIN = 60         # JWT 过期前提前刷新的安全余量（秒），避免用例跑到一半 token 过期
LOCK_TIMEOUT = 120      # 等待文件锁的最长秒数，超时说明有进程卡死，宁可报错也不无限等待


def _cache_path(key):
    """缓存数据文件路径：.cache/<键>.json"""
    return os.path.join(Config.CACHE_DIR, f"{key}.json")


def _lock_path(key):
    """锁文件路径：.cache/<键>.lock（内容为空，锁的语义由 flock 系统调用承载）"""
    return os.path.join(Config.CACHE_DIR, f"{key}.lock")


@contextlib.contextmanager
def lock(key, timeout=LOCK_TIMEOUT):
    """获取跨进程独占锁（同一 cache 键全局唯一），用法：with step_cache.lock("login"): ...

    为什么不用阻塞式 flock（fcntl.LOCK_EX）？
    阻塞式没有超时机制：若持锁进程挂死（如卡在网络请求上），其他 worker 会永远等待。
    这里用"非阻塞尝试（LOCK_NB）+ 0.05 秒轮询"的方式，等待超过 timeout 秒就抛
    TimeoutError，让问题快速暴露，而不是把 CI 卡死。
    """
    if fcntl is None:
        raise RuntimeError("当前平台不支持 fcntl 文件锁，setup 步骤缓存不可用")
    os.makedirs(Config.CACHE_DIR, exist_ok=True)
    lock_file = open(_lock_path(key), "w")
    deadline = time.time() + timeout
    try:
        while True:
            try:
                # LOCK_EX 独占锁 + LOCK_NB 不阻塞：成功拿到锁则跳出循环
                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                # 锁被其他进程持有：睡 0.05 秒再试，直到超时
                if time.time() > deadline:
                    raise TimeoutError(f"等待步骤缓存锁超时（{timeout}s）: {key}")
                time.sleep(0.05)
        yield
    finally:
        # 无论 with 块内是否异常，都要释放锁并关闭文件
        fcntl.flock(lock_file, fcntl.LOCK_UN)
        lock_file.close()


def get(key):
    """读取缓存，返回 {"提取的变量名": 值, ...}；未命中返回 None。

    以下情况都视为未命中（返回 None）：
    - 缓存文件不存在（第一次运行，或两个 worker 都还没写）
    - 文件内容损坏（如被手动改坏、JSON 不完整）
    - 已过期（expires_at 早于当前时间）
    """
    try:
        with open(_cache_path(key), encoding="utf-8") as f:
            entry = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if entry.get("expires_at", 0) <= time.time():
        return None
    return entry.get("variables")


def put(key, variables, ttl=None):
    """写入缓存。

    缓存文件内容形如：
        {"variables": {"token": "Bearer eyJ..."}, "expires_at": 1796896350.7}

    ttl（有效期，秒）计算优先级：
        1. 显式传入的 cache_ttl（YAML 步骤里写的 cache_ttl）
        2. 从 JWT 的 exp 字段推算（提前 EXP_MARGIN 秒）
        3. 默认 DEFAULT_TTL（600 秒）

    原子写入：先写 <键>.json.tmp，写完后用 os.replace 原子替换正式文件。
    os.replace 在同一文件系统内是原子操作——其他进程读缓存时，
    要么读到替换前的旧文件、要么读到替换后的新文件，绝不会读到写了一半的 JSON。
    """
    ttl = ttl or infer_ttl(variables) or DEFAULT_TTL
    entry = {"variables": variables, "expires_at": time.time() + ttl}
    os.makedirs(Config.CACHE_DIR, exist_ok=True)
    tmp_path = _cache_path(key) + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(entry, f, ensure_ascii=False)
    os.replace(tmp_path, _cache_path(key))
    logger.info(f"  步骤缓存 [{key}] 有效期 {int(ttl)}s")


def infer_ttl(variables):
    """根据提取到的变量推算缓存有效期（秒），无法推算返回 None。

    例：登录接口返回的 token 是 JWT，payload 里有 {"exp": 1796896411}；
        推算 TTL = exp - 当前时间 - 60 秒余量 ≈ 540 秒。
    效果：token 有效多久，缓存就有效多久，用例始终不会拿着快过期的 token 去请求。
    如果提取的变量里没有 JWT（如普通 opaque token），返回 None，由调用方用默认值。
    """
    for value in variables.values():
        exp = _jwt_exp(value)
        if exp:
            return max(1, int(exp - time.time() - EXP_MARGIN))
    return None


def _jwt_exp(value):
    """从 JWT 字符串中解析出 exp（过期时间戳，秒），解析失败返回 None。

    JWT 结构：header.payload.signature，三段 base64url 编码的 JSON，用 . 分隔：
        eyJhbGciOi...（header）.eyJleHAiOjE3...（payload）.xxxxx（signature）
    这里只需要 payload 里的 exp，所以只解码第二段，不校验签名（不验证真伪，只看过期时间）。

    兼容 "Bearer xxx" 前缀：YAML 里 extract 的往往就是完整的 Authorization 头值。
    """
    if not isinstance(value, str):
        return None
    # 去掉 "Bearer " 前缀，只保留 token 本体
    token = value.split()[-1] if value.lower().startswith("bearer ") else value
    parts = token.split(".")
    if len(parts) != 3:
        return None  # 不是 JWT（三段式），交给调用方用默认 TTL
    try:
        # JWT 的 base64url 编码省略了末尾的 = 填充，解码前需补回
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return payload.get("exp")
    except Exception:
        return None  # 内容不是合法 JSON/base64 时按非 JWT 处理
