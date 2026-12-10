# API 自动化测试框架

基于 **pytest + requests + Allure** 的数据驱动接口测试框架，配套 **GitHub Actions** 持续集成：自动运行测试、质量门禁、发布 Allure 报告到 GitHub Pages，并推送飞书通知。

## 项目结构

```text
├── .github/
│   ├── workflows/test.yaml       # GitHub Actions 工作流
│   └── scripts/quality_gate.py   # 质量门禁（通过率校验）
├── common/                       # 公共封装：请求、断言、日志、YAML、用例执行
├── config/settings.py            # 测试环境与目录配置（BASE_URL 等）
├── data/test_case.yaml           # 接口测试用例（数据驱动）
├── testcases/                    # pytest 测试入口
├── conftest.py                   # api fixture（会话级共享 HTTP 会话）
├── logs/                         # 运行日志
├── reports/                      # 本地 Allure 结果与 HTML 报告
├── requirements.txt              # Python 依赖
└── run.py                        # 本地一键运行：测试 → 生成报告 → 打开报告
```

## 本地运行

```bash
pip install -r requirements.txt

# 一键运行：执行测试并生成、打开 Allure HTML 报告（需本机安装 Allure CLI）
python run.py

# 只运行测试并收集 Allure 原始结果
pytest --alluredir=allure-results -q
```

- 测试目标地址、超时等在 `config/settings.py` 中配置。
- 用例写在 `data/test_case.yaml`，通过 `testcases/test_login.py` 参数化执行。
- 本地一键运行的结果输出到 `reports/allure-results` 与 `reports/html`；CI 中使用根目录的 `allure-results`。

## 用例编写规范

框架已支持并行执行（pytest-xdist）：**每条用例运行时持有独立的 HTTP 会话和变量池**，用例之间互不影响。因此依赖接口必须声明在用例的 `setup` 中，**禁止**在用例之间通过变量传递数据。

```yaml
- name: 查询用户列表
  setup:                          # 前置依赖：在用例自己的上下文里执行
    - name: 登录获取token
      request:
        method: post
        url: /login
        json:
          email: fulano@qa.com
          password: "teste"
      extract:
        token: $.authorization
      validate:
        - eq: ["status_code", 200]   # 依赖失败则本用例直接失败
  request:
    method: get
    url: /usuarios
    headers:
      Authorization: "${token}"      # 只引用本用例 setup 提取的变量
  validate:
    - eq: ["status_code", 200]
```

- `extract` 提取的变量通过 `${变量名}` 在本用例内引用（setup 提取 → 主请求消费），变量用例内封闭。
- 内置变量 `${timestamp}`、`${random_str}` 可用于生成唯一测试数据，避免并行执行时造数冲突。
- 并行执行：`pytest -n auto`；本地一键 `python run.py` 已默认并行。
- 详细改造方案见 [并行执行改造方案.md](并行执行改造方案.md)。

### 用 YAML 锚点复用公共 setup 步骤

同一文件内多条用例的 setup 步骤相同（如都要先登录）时，可用 YAML 锚点定义一次、多处引用，避免复制粘贴。锚点用 `&名称` 定义、`*名称` 引用：

```yaml
# data/test_case.yaml
# 注意：YAML 顶层每条都会被收集为用例，因此锚点定义在第一条使用它的用例内，
# 不要把模板作为顶层独立条目（否则它会被当成一条用例执行）
- name: 查询用户列表
  setup:
    - &login                    # 首次使用时定义锚点
      name: 登录获取token
      request:
        method: post
        url: /login
        json:
          email: fulano@qa.com
          password: "teste"
      extract:
        token: $.authorization
      validate:
        - eq: ["status_code", 200]
  request:
    method: get
    url: /usuarios
    headers:
      Authorization: "${token}"
  validate:
    - eq: ["status_code", 200]

- name: 查询商品列表
  setup:
    - *login                    # 后续用例引用，等价于展开同一段步骤
  request:
    method: get
    url: /produtos
    headers:
      Authorization: "${token}"
  validate:
    - eq: ["status_code", 200]
```

注意事项：

- 锚点是**引用而非复制**（所有引用共享同一个字典对象），不要修改步骤内容；框架内部已做拷贝保护（`case_runner._run_step` 先拷贝 `request` 再处理），引用是安全的。
- 锚点只在**同一个 YAML 文件内**有效，不能跨文件引用。
- 锚点定义在第一条用例内，若删除/重排该用例会导致后续引用报"未定义锚点"错误，调整时一并检查。
- 依赖链多长都可以拉平成扁平步骤列表表达，因此不提供嵌套 setup。

### 登录等受限接口：setup 步骤缓存

如果登录接口有频率/并发限制，或"单账号单会话"限制（新登录会使旧 token 失效、并行 worker 互相踢下线），给 setup 步骤加 `cache` 键即可：

```yaml
setup:
  - name: 登录获取token
    cache: login          # 缓存键：整个测试运行期间只真正执行一次
    # cache_ttl: 600      # 可选：缓存秒数；默认按 token 的 JWT exp 推算（提前 60 秒），否则 600 秒
    request:
      method: post
      url: /login
      json:
        email: fulano@qa.com
        password: "teste"
    extract:
      token: $.authorization
    validate:
      - eq: ["status_code", 200]
```

**完整示例（可直接放到 `data/test_case.yaml` 运行）：前两条用例共用一次登录，第三条演示"缓存登录 + 实时造数"**

```yaml
# 第一条用例：定义带缓存的登录步骤（&login），并真正执行一次
- name: 查询用户列表
  setup:
    - &login
      name: 登录获取token
      cache: login                 # 缓存键：整个运行期间所有 worker 只真正执行一次
      request:
        method: post
        url: /login
        json:
          email: fulano@qa.com
          password: "teste"
      extract:
        token: $.authorization
      validate:
        - eq: ["status_code", 200]
  request:
    method: get
    url: /usuarios
    headers:
      Authorization: "${token}"
  validate:
    - eq: ["status_code", 200]

# 第二条用例：直接引用登录步骤（*login），运行时不发登录请求，直接用缓存 token
- name: 查询商品列表
  setup:
    - *login
  request:
    method: get
    url: /produtos
    headers:
      Authorization: "${token}"
  validate:
    - eq: ["status_code", 200]

# 第三条用例：缓存登录 + 实时造数的组合
- name: 创建并查询商品
  setup:
    - *login                      # 登录：命中缓存，不发请求
    - name: 创建商品              # 造数：不加 cache，数据每次新建
      request:
        method: post
        url: /produtos
        headers:
          Authorization: "${token}"
        json:
          nome: "手机-${random_str}"   # 唯一名称：并行执行时避免数据冲突
          preco: 100
          descricao: "测试商品"
          quantidade: 10
      extract:
        produto_id: $._id
      validate:
        - eq: ["status_code", 201]
  request:
    method: get
    url: "/produtos/${produto_id}"   # url 中的变量同样会被替换
    headers:
      Authorization: "${token}"
  validate:
    - eq: ["status_code", 200]
```

运行 `pytest -n 2` 后的日志效果（无论用例分到哪个 worker、谁先执行，登录都只发生一次）：

```text
# 第一个执行到登录步骤的用例：真正发请求，并写入缓存
→ 请求 POST https://serverest.dev/login
← 响应 [200] {...}
  步骤缓存 [login] 有效期 539s

# 其他用例：命中缓存，没有发出登录请求
  命中步骤缓存 [login]，注入变量: {'token': 'Bearer eyJhbGciOiJIUzI1NiIs...'}
→ 请求 GET https://serverest.dev/usuarios
```

Allure 报告里也能直观看到：缓存命中的用例，登录步骤显示为「[setup] 登录获取token（命中步骤缓存 login）」，且没有响应内容附件。

想强制重新登录（如换了测试账号或环境），删掉缓存目录再跑即可：

```bash
rm -rf .cache
```

行为说明：

- 缓存**跨 pytest-xdist worker 进程共享**（文件锁 + 加锁后二次检查，存放于 `.cache/<键>.json`）：无论用例数和并行度多少，同一次运行只登录一次，全部用例复用同一个 token——同时解决限流和单会话互踢两个问题。
- 缓存过期后自动重新登录：优先使用显式 `cache_ttl`，否则从 JWT `exp` 推算（提前 60 秒），都没有则默认 600 秒。
- 不同账号请使用不同缓存键（如 `login-admin`）。
- 只对"依赖"接口使用：造数类步骤不要加 `cache`（数据需每次新建），负向登录用例（测试登录本身）也不要加。
- `.cache/` 已在 `.gitignore` 中忽略。

**实现原理（简要）**

缓存的核心问题：多个并行 worker 同时跑到登录步骤时，怎么保证只有一个人真正登录？答案是把"检查 + 执行 + 写入"三步放进同一把跨进程锁里。

以 worker A、B 同时执行到登录步骤为例（详见 [common/step_cache.py](common/step_cache.py) 顶部注释）：

```text
worker A                              worker B
────────                              ────────
① 读缓存 → 没有
② 抢文件锁（独占）
③ 再读缓存 → 仍然没有（锁内二次检查）
④ 发登录请求 → 拿到 token
⑤ 写入缓存 → 释放锁
                                      ⑥ 抢到锁
                                      ⑦ 再读缓存 → 命中！
                                      ⑧ 注入 token，跳过请求
继续执行用例                          继续执行用例
```

- **缓存文件**：`.cache/<键>.json`，内容为 `{"variables": {"token": "..."}, "expires_at": 时间戳}`；
- **跨进程锁**：`fcntl.flock` 文件锁，同一缓存键全局唯一；持锁进程异常退出时操作系统自动释放，不会死锁；
- **锁内二次检查**：第 ③/⑦ 步——后拿到锁的 worker 发现缓存已被写好，直接复用，不再登录。这是"只登录一次"的真正保证；
- **过期时间**：写入时从 JWT payload 的 `exp` 字段解码推算（提前 60 秒过期），token 有效多久缓存就有效多久，过期后下一个用例自动重新登录；
- **原子写入**：先写 `.tmp` 临时文件再 `os.replace` 原子替换，并发读取永远不会读到写了一半的 JSON；
- **只缓存 extract 变量**：写入发生在断言通过之后，且只存步骤 `extract` 声明的变量，不会把用例私有变量扩散出去。

请求层自带 429 限流自动重试，参数在 [config/settings.py](config/settings.py) 中调整：

```python
RETRY_STATUS_CODES = {429}   # 命中该状态码时自动重试
RETRY_TIMES = 3              # 最大重试次数
RETRY_BACKOFF_BASE = 1.0     # 指数退避基数（秒），带随机抖动避免多 worker 同时重试
```

> 重试优先使用 `Retry-After` 响应头；只对 429 重试是因为请求被限流拒绝时尚未被服务端处理，重试是安全的（POST 也不会重复造数）。

---

# GitHub Actions 配置说明

工作流 `Api Test & Report` 定义在 [.github/workflows/test.yaml](.github/workflows/test.yaml)。代码推送到 `release` 分支后会自动：

1. 安装依赖并运行 pytest（Allure 收集结果）
2. 执行质量门禁（通过率低于 90% 时判定失败）
3. 生成 Allure HTML 报告并发布到 GitHub Pages
4. 通过飞书机器人推送测试结果

## 触发方式

```yaml
on:
  push:
    branches: [release]   # 推送到 release 分支时自动运行
  workflow_dispatch:      # 支持在 Actions 页面手动运行
```

- **自动触发**：提交并推送到 `release` 分支。
- **手动触发**：Actions → 左侧选择 `Api Test & Report` → 右侧 `Run workflow`。
  - 注意：`Run workflow` 按钮只在该工作流文件存在于**默认分支（main）**时才会显示。目前文件只放在 `release` 上，所以按钮不会出现；把 `test.yaml` 合并到 `main` 后即可。

## 一次性配置（GitHub 仓库端）

### 1. 确认 Actions 已启用

仓库 **Settings → Actions → General**，确认 Actions 处于启用状态（新建仓库默认启用）。

工作流中已声明以下权限，供 Deploy 步骤向 `gh-pages` 分支推送：

```yaml
permissions:
  contents: write
```

> 如果仓库或组织限制了默认 Workflow 权限，需要确认没有策略禁止 `GITHUB_TOKEN` 写权限。

### 2. 配置仓库 Secrets

路径：**Settings → Secrets and variables → Actions → New repository secret**

| Secret 名称 | 是否必填 | 说明 |
| --- | --- | --- |
| `FEISHU_WEBHOOK_URL` | 必填 | 飞书自定义机器人的 Webhook 地址，形如 `https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx` |
| `FEISHU_SECRET` | 可选 | 机器人安全设置开启「签名校验」时填写；不填则以普通消息发送 |

> 未配置 `FEISHU_WEBHOOK_URL` 时，通知步骤会失败，但该步骤设置了 `continue-on-error: true`，不影响流水线整体结果。

### 3. 配置 GitHub Pages

工作流最后一步（`peaceiris/actions-gh-pages`）会把 `allure-report` 推送到 `gh-pages` 分支。需要让 Pages 从该分支发布：

1. 首次运行时 `gh-pages` 分支还不存在，先跑一次工作流（Deploy 步骤会自动创建该分支）。
2. 打开 **Settings → Pages → Build and deployment**。
3. **Source** 选择 **Deploy from a branch**（不要选 "GitHub Actions"，本工作流不是用官方 `deploy-pages` 方式发布的）。
4. **Branch** 选择 `gh-pages`，目录选择 `/ (root)`，点击 **Save**。
5. 等待约 1 分钟，报告地址为：

```text
https://<GitHub 用户名>.github.io/<仓库名>/
```

> 判断是否配置正确：Pages 设置保存后，每次工作流运行都会自动触发 Pages 构建；`gh-pages` 分支根目录下应有 `index.html`。

### 4.（可选）默认分支同步

自动触发只依赖 `release` 分支上的工作流文件；手动按钮依赖默认分支（`main`）上的工作流文件。按需将 `test.yaml` 合并/ Cherry-pick 到 `main`。

## 工作流步骤说明

| # | 步骤 | 说明 |
| --- | --- | --- |
| 1 | Checkout code | 拉取仓库代码 |
| 2 | Set up Python | 安装 Python `3.15`（见 `python-version`） |
| 3 | Install dependencies | `pip install -r requirements.txt` |
| 4 | Load Allure history from gh-pages | 把 `gh-pages` 分支检出到 `gh-pages/`，用于 Allure 趋势图；`continue-on-error: true`（首次分支不存在时会报错但不影响流水线） |
| 5 | Copy previous history into results | 将 `gh-pages/history` 复制到 `allure-results/`，否则趋势图永远为空 |
| 6 | Run pytest with Allure | `pytest --alluredir=allure-results -q || true`；用例失败不会直接让流水线失败，交给质量门禁判定 |
| 7 | Quality Gate | 执行 `.github/scripts/quality_gate.py --threshold 0.90 --results allure-results` |
| 8 | Install Allure CLI | 下载 Allure 2.27.0 并安装 |
| 9 | Generate Allure report | `allure generate allure-results -o allure-report --clean` |
| 10 | Deploy to GitHub Pages | 推送 `allure-report` 到 `gh-pages` 分支，`keep_files: true` 保留历史文件 |
| 11 | Notify Feishu | 推送结果到飞书；配置了 `FEISHU_SECRET` 时自动带签名；失败不影响流水线 |

第 4–5、7–11 步均设置了 `if: always()`：即使 pytest 失败，也会继续执行门禁、生成报告、部署并通知。第 6 步（pytest）通过 `|| true` 忽略 pytest 的失败退出码，流水线最终是否失败由第 7 步质量门禁决定。

## 质量门禁

`quality_gate.py` 扫描 `allure-results/*-result.json`：

- 通过率 = `passed 用例数 / 全部结果数`（skipped 也计入分母）
- 通过率低于 `--threshold`（默认 `0.90`）时脚本 `exit 1`，该步骤失败，流水线整体失败
- 未找到任何结果文件时直接判定失败

调整阈值只需修改 `test.yaml` 中 Quality Gate 步骤的参数，例如：

```yaml
run: |
  python .github/scripts/quality_gate.py --threshold 0.95 --results allure-results
```

## 本地复现 CI 流程

```bash
pip install -r requirements.txt

# 运行测试并收集 Allure 结果
pytest --alluredir=allure-results -q

# 执行质量门禁
python .github/scripts/quality_gate.py --threshold 0.90 --results allure-results

# 可选：本地生成报告（需要安装 Allure CLI）
allure generate allure-results -o allure-report --clean
```

## 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| Actions 页签看不到该工作流 | ① 文件名后缀不是 `.yml` / `.yaml`（如 `.ymal`，GitHub 会直接忽略）；② `on.push.branches` 拼写或格式错误（如 `branchs:[release]`，冒号后必须有空格）；③ 工作流文件不在被推送的分支上 |
| Actions 页签提示 Invalid workflow file | 用 YAML 校验工具检查缩进与字段拼写，重点检查 `on`、`jobs`、`steps` 层级 |
| 首次运行 `Load Allure history from gh-pages` 报 `The process '/usr/bin/git' failed with exit code 1` | 首次运行时 `gh-pages` 分支尚不存在（由本次运行的 Deploy 步骤创建），属预期现象；该步骤已 `continue-on-error`，不影响结果。后续运行不再出现 |
| Node.js 20 is deprecated 警告 | 只是弃用警告，不影响运行；可将 `actions/checkout@v4`、`actions/setup-python@v5` 升级到大版本（当前最新 v7） |
| 报告地址 404 | 检查 Settings → Pages 的 Source 是否为 `Deploy from a branch` + `gh-pages` / `root`；确认 Deploy 步骤成功且 `gh-pages` 根目录存在 `index.html`；保存设置后等待约 1 分钟构建 |
| Allure 趋势图为空 | 首次运行没有历史数据；后续运行会通过步骤 4/5 拉取 `gh-pages/history`，趋势从第二次运行开始出现 |
| 飞书没收到通知 | ① 检查 `FEISHU_WEBHOOK_URL` / `FEISHU_SECRET` 名称是否一致；② 检查机器人安全设置（关键词 / IP / 签名）是否满足；③ 查看 Notify Feishu 步骤日志（该步骤失败不会让流水线失败） |
| `setup-python` 找不到 3.15 | 将该版本改为 GitHub 托管 Runner 支持的版本（如 `"3.14"`、`"3.13"`） |
| Quality Gate 失败 | 打开 Actions 日志和 Allure 报告定位失败用例；确认测试通过率是否低于阈值，必要时调整 `--threshold` |
| 有用例失败但通过率高于阈值，流水线仍然失败 | pytest 步骤本身会因为用例失败返回非 0 退出码，导致整个 Job 失败，这与质量门禁无关；已在 Run pytest 步骤加 `|| true`，改由 Quality Gate 判定。若仍出现，确认 workflow 文件是最新版本 |
