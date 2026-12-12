# Muse2API 实战复刻指南：反代 Meta 个人智能体 Muse 接入 Manim 视频与 LaTeX PDF 答疑

> 一份从 0 到 1 完整跑通的实战记录：在 4 核 4G Linux 服务器上部署 `muse2api` 反代 Meta 个人智能体（`muse.ai` 每周免费 1 亿计算额度），攻克 **Cookie 抓取导入**、**LaTeX 排版 PDF 答疑防 KaTeX 破坏**、**Manim 动画代码首行语言标签报错** 三大核心难点，最终实现稳定出片与出 PDF。

---

## 一、选型与架构：为什么选 `czg86389-hub/muse2api`？

围绕 Meta Muse 生态，常见有三类开源反代项目，先区分清楚避免走弯路：

| 项目 | 走的通道 | 登录方式 | 适合场景 |
|---|---|---|---|
| `magpie-muse-auth` | Muse Code 开发者订阅通道 | 设备码登录 | 有 Muse Code 订阅时用，**不是** `muse.ai` 网页免费 1 亿额度 |
| `magpie-muse-web` | `muse.ai` 网页免费额度 | 需在本机弹出桌面版 Chrome/Edge 登录 | 适合有图形界面的个人电脑（Mac/Win） |
| **`czg86389-hub/muse2api`（本项目采用）** | **`muse.ai` 网页免费额度** | **Docker 无头部署 + 浏览器 Cookie 一键导入 + 15 分钟自动保活** | **最适合无桌面 Linux 服务器，直接输出标准 OpenAI 接口** |

### 整体调用链路

```mermaid
flowchart LR
    A["用户 / 网站前端 / QQ 机器人"] --> B["后端服务 (Manim / LaTeX PDF)"]
    B -->|"OpenAI /v1/chat/completions<br/>model: muse-spark"| C["muse2api 容器 (:18610)<br/>Chromium CDP + 账号池"]
    C -->|"维持 Cookie 会话<br/>每 15 分钟自动保活"| D["Meta 个人智能体 (muse.ai)"]
    B -->|"1. 剥离首行 python 标签"| E["Manim 渲染引擎 → MP4"]
    B -->|"2. 强制 ```latex 代码块"| F["XeLaTeX 两遍编译 → PDF"]
```

---

## 二、服务器环境与一键部署（4 核 4G 实测）

实测环境：Ubuntu/Debian 4 核 4G（`3.8 GiB` RAM + `3.0 GiB` Swap，磁盘剩余 `12 GB`，服务器可直连 `github.com` 与 `muse.ai`）。

### 1. 拉取上游 `muse2api` 源码
```bash
git clone --depth 1 https://github.com/czg86389-hub/muse2api.git /opt/muse2api
cd /opt/muse2api
```

### 2. 配置 `.env`（可参考本仓库 `.env.example`）
```bash
KEY="m2a_$(openssl rand -hex 18)"
cat > /opt/muse2api/.env <<EOF
MUSE2API_KEY=${KEY}
MUSE2API_HOST=0.0.0.0
MUSE2API_PORT=18610
MUSE2API_PUBLIC_BASE=
MUSE2API_CHROMIUM=/usr/bin/chromium
MUSE2API_CDP_PORT=19210
MUSE2API_IMAGE_TIMEOUT=240
MUSE2API_VIDEO_TIMEOUT=600
MUSE2API_CHAT_TIMEOUT=300
MUSE2API_CONCURRENCY=2
MUSE2API_KEEPALIVE_DISABLED_ACCOUNTS=0
MUSE2API_REF_IMAGE_LOCAL_FILES=0
MUSE2API_REF_IMAGE_PRIVATE_FETCH=0
MUSE2API_ESTIMATE_USAGE=1
EOF
chmod 600 /opt/muse2api/.env
echo "你的密钥: ${KEY}"
```

### 3. 构建并启动容器（关键：加内存保护上限）
> **经验提示**：上游默认 `docker-compose.yml` 的 `shm_size` 给了 `2gb`，在 4G 小内存服务器上偏大。实测改为 `--shm-size=512m --memory=1200m` 既能稳定跑 Chromium，又不会挤占宿主机 Manim 渲染和机器人内存（启动后宿主机可用内存仍保持 `2.3 GiB`）。

```bash
docker build -t muse2api:latest /opt/muse2api
docker run -d \
  --name muse2api \
  --restart always \
  --init \
  --shm-size=512m \
  --memory=1200m \
  -p 18610:18610 \
  --env-file /opt/muse2api/.env \
  -v /opt/muse2api/data:/app/data \
  muse2api:latest
```

启动后验证模型列表：
```bash
curl -s http://127.0.0.1:18610/v1/models \
  -H "Authorization: Bearer <你的MUSE2API_KEY>"
```
会返回三个模型：`muse-spark`（对话/代码）、`muse-image`（生图）、`muse-video`（视频）。

---

## 三、难点一：抓取并导入 `muse.ai` Cookie

`muse2api` 依赖有效会话 Cookie（核心字段：`hatch_sess`、`hatch_vml`、`hatch_gw`、`hatch_native_auth_device`）。导入成功后，容器内置守护进程会**每 15 分钟自动保活续期**，无需频繁重抓。

提供三种实操方案，按上手难度从低到高排序：

### 方案 A：使用桌面端 AI Agent 辅助抓取（本次实战最终方案）
如果你不熟悉浏览器开发者工具或扩展加载，可以直接让具备本机桌面操作能力的 AI（例如 **GPT-6.3 Astra**）在你已经登录 `muse.ai` 的本机 Chrome 中自动读取 Cookie，或协助完成扩展导入，最省心。

### 方案 B：使用 `muse2api` 官方配套 Chrome 扩展（推荐）
1. 从服务器下载 `/opt/muse2api/extension` 文件夹（或直接在 `http://<服务器IP>:18610` 管理页下载扩展 zip 并解压）；
2. 打开 Chrome → 右上角 `⋮` → **扩展程序** → **管理扩展程序** → 打开右上角 **开发者模式**；
3. 点击 **加载已解压的扩展程序**，选中 `extension` 文件夹；
4. 切回已登录 `muse.ai` 的标签页，点击右上角拼图图标中的 **muse2api** 扩展，填入：
   - 服务地址：`http://<服务器IP>:18610`
   - API Key：`<你的MUSE2API_KEY>`
   点击 **Read & Import（读取并导入）** 即可。

### 方案 C：Chrome 开发者工具手动复制（零扩展）
1. 在已登录的 `muse.ai` 页面空白处右键 → **检查**；
2. 切到 **Network（网络）** → 刷新页面 → 点击第一条发往 `muse.ai` 的请求；
3. 右侧 **Headers（标头）** → **Request Headers** 中找到 `cookie:`，右键 **Copy value**，粘贴到 `http://<服务器IP>:18610` 管理页的导入框中。

> **注意**：隔离沙箱内置浏览器（如某些 IDE 的受限浏览器）出于安全限制会屏蔽 Cookie 读取接口，请务必在**系统原生 Chrome/Edge** 中操作。

---

## 四、难点二：LaTeX 排版 PDF 答疑踩坑与修复

### 踩坑现象
接入 `muse-spark` 后，首次跑 LaTeX 排版 PDF 答疑直接失败，报错：`AI 没有给出有效的 LaTeX 文档`。

### 根因定位
抓包查看 `muse-spark` 原始返回发现：
1. `muse2api` 是通过 Chromium CDP 从 `muse.ai` **网页渲染后的 DOM** 提取回复文本；
2. 当模型在代码块之外直接输出裸 LaTeX 公式（如 `\int_0^1 x^2 dx`）时，`muse.ai` 网页端的 KaTeX 会把公式渲染成零散的 DOM 文本（`∫\n0\n1\n𝑥\n2\n...`），彻底破坏 LaTeX 源码；
3. 同时模型末尾有时会重复输出自定义分隔符（如末尾多一个 `<<<TEX>>>`）。

### 彻底修复方案（代码见 `snippets/extract_qa_output.py`）
1. **提示词隔离（仅对 `muse` 线路追加，不影响其他模型）**：
   在发给 `muse-spark` 的用户消息末尾追加一句约束：
   ```text
   （重要：请务必把完整的 LaTeX 源码放在一个 ```latex ... ``` 代码块内输出，不要在代码块外直接写裸公式，以免网页渲染破坏源码。）
   ```
   这样 `muse.ai` 会把整份 LaTeX 渲染在 `<pre><code>` 中，`muse2api` 提取出来的就是 **100% 原始无损源码**。
2. **解析器增强**：在 `extract_qa_output()` 中优先提取包含 `\documentclass` 的 ` ```latex / ```tex ` 代码块，并剥离末尾残留的 `<<<TEX>>>` 标记。

### 实测效果
- AI 撰写完整 LaTeX 讲义：**`18 秒`**
- `xelatex` 两遍编译 + 容错守卫出片：**总耗时 `44.4 秒`**，成功生成 `56 KB` 精美排版 PDF。

---

## 五、难点三：Manim 数学/物理/化学动画踩坑与修复

### 踩坑现象
接入 `muse-spark` 跑 Manim 视频时，代码能生成并通过 AST 安全检查，但一进入 Manim 渲染进程立刻退出码 1，日志报错：
```text
File "/work/scene.py", line 1496, in <module>
    python
NameError: name 'python' is not defined
```

### 根因定位
`muse.ai` 网页端渲染 Python 代码块时，顶部自带一个语言标签 `python`。`muse2api` 从 DOM 抓取文本后，外层的三反引号 ` ``` ` 消失了，但第一行残留了一个裸的单词 `python`：
```python
python
class MainScene(BaseScene):
    ...
```
原本的 `extract_code()` 只剥离了反引号，没有剥离首行裸语言标签，导致 Python 解释器把 `python` 当成未定义变量执行。

### 彻底修复方案（代码见 `snippets/extract_code.py`）
在代码提取函数末尾增加一行正则剥离：
```python
code = re.sub(r"^(?:python3?|py)\s*\n+", "", code, flags=re.I)
```

### 实测效果
- AI 编写 Manim 代码：**`16 秒`**，一次通过安全检查
- Manim 渲染 + 抽帧画面复核：**`43 秒`**，0 重试一次通过
- **全程总耗时：`59 秒`**，顺利输出完整 MP4 动画。

---

## 六、快速验证脚本

导入 Cookie 后，可直接运行本仓库自带的验证脚本检查账号池、对话连通性与代码块输出：

```bash
export MUSE2API_BASE_URL="http://127.0.0.1:18610"
export MUSE2API_KEY="m2a_your_key_here"
python3 scripts/test_muse_api.py
```

---

## 目录结构

```text
.
├── README.md                      # 完整实战复刻文档（本文档）
├── docker-compose.yml             # 适配 4G 小内存服务器的 Compose 配置
├── .env.example                   # 脱敏环境变量模板
├── scripts/
│   └── test_muse_api.py           # 账号池 + muse-spark 连通性一键测试脚本
└── snippets/
    ├── extract_code.py            # Manim/Python 代码提取（修复首行裸 python 标签）
    └── extract_qa_output.py       # LaTeX PDF 提取（防 KaTeX 破坏 + 代码块提取）
```

## 免责声明
本项目仅记录技术集成方案与个人学习研究过程中的排错经验，不含任何账号凭证或密钥。请遵守相关平台服务条款，合理使用。
