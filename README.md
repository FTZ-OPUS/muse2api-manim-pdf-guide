# Muse2API 实战复刻指南：反代 Meta 个人智能体 Muse 接入 Manim 视频与 LaTeX PDF 答疑

> 一份从 0 到 1 的实战记录：在 4 核 Linux 服务器上部署 `muse2api`，把 Muse 网页会话接成网站可调用的 OpenAI 兼容接口，并由网站本机的 XeLaTeX 和 Manim 完成 PDF 与 MP4 渲染。文中的额度和耗时来自特定账号与样例，可能随 Muse 服务、账号和任务变化。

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
    B -->|"提取并校验 Python/Manim 源码"| E["Manim 渲染引擎 → MP4"]
    B -->|"提取 Muse LaTeX 正文，套网站模板"| F["XeLaTeX 两遍编译 → PDF"]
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

### 方案 A：桌面端 AI Agent 协助安装扩展
如果你不熟悉扩展加载，可以让桌面 Agent 帮忙打开管理页、下载并安装官方扩展。由账号本人在已登录 Muse 的 Chrome 中点击扩展的 **Read & Import（读取并导入）**，把会话直接交给自己管理的 Muse2API 服务器。不要把 Cookie 粘贴进聊天、截图、Issue 或代码仓库。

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
- 一次网站答疑任务成功返回完整 LaTeX 讲义，网站使用 XeLaTeX 编译出 PDF。
- `xelatex` 两遍编译 + 容错守卫出片：原记录为 **总耗时 `44.4 秒`**，样例 PDF `56 KB`。耗时与文件大小只描述当时那次运行。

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
- **全程总耗时：`59 秒`**，当次运行输出完整 MP4 动画。这个数字是单条样例的记录，不代表每条任务都能在 59 秒内完成。

---

## 六、网站实际接入：Muse 写内容，网站负责 PDF 和视频渲染

这里的“反代能做 PDF 和视频”指 Muse 作为网站选中的模型线路，负责返回答疑 LaTeX 或 Manim Python 源码。最终文件由网站自己的 Linux 渲染环境生成。PDF 使用服务器上的 XeLaTeX、ctex 和 Fandol 中文字体。视频使用服务器上的 Manim 渲染器并输出 MP4。

网站的 PDF 答疑入口把所选线路明确传为 `muse`，并保存实际线路。Muse 请求要求返回完整的 LaTeX 文档、TikZ 图和 `MUSE_QA_COMPLETE` 结束标记。反代对 Muse 答疑启用完整回复等待逻辑，忽略“正在准备”一类中间消息，只在收到 `\\end{document}` 和结束标记后把结果交给网站。超时则报任务失败，不能把中间状态误当成完整答案。

网站收到回复后执行以下检查和编译步骤：

1. 从 Muse 的 `latex` 代码块提取完整文档，必须同时包含 `\\begin{document}` 与 `\\end{document}`。
2. 保留 Muse 写出的题目、证明、公式和 TikZ 配图正文，将正文放进网站固定的 ctex/tcolorbox 页眉模板。Muse 自带的文档骨架、页眉设置和布局选项不会覆盖网站样式。
3. 用 `xelatex -no-shell-escape -halt-on-error` 编译两遍。Muse 路线编译失败时，任务报告 LaTeX 错误并结束，不发布残缺 PDF。
4. 成功后网站把 PDF 存入用户媒体目录，按已有任务接口提供预览和下载。

视频工坊沿用同一个 `muse` 模型路由，但流程是 Manim 源码渲染：

1. Muse 按网站提示生成 Manim 场景代码，其中数学曲线、几何图形和动画由 Muse 写进场景。
2. `extract_code()` 提取代码块，并移除 Muse 页面 DOM 抓取后偶尔残留在首行的 `python`/`py` 标签。
3. 网站先用 AST 与安全规则检查代码。未通过时把具体规则反馈给 Muse 重写。
4. 检查通过后由网站 Manim worker 实际渲染。若渲染报错，网站把 traceback 发回 Muse 修复并按配置重试。渲染成功后网站存储并交付 MP4。

这条链路把文件格式和渲染工具固定在网站侧，所以 Muse 的 LaTeX 或 TikZ 内容不会被网页 KaTeX 直接当作 PDF 排版，Manim 代码也由真实渲染器验证。它能保证只有格式完整、编译或渲染成功的结果才标记完成并交付。模型每次生成的数学内容、TikZ 图和 Python 代码仍可能出错，Muse 上游也可能超时或不可用。遇到这些情况时，任务应显示失败和错误信息，不应伪报成功。

### 端到端验证记录

| 网站任务 | Muse 返回内容 | 网站后处理 | 结果 |
| --- | --- | --- | --- |
| `#712` 视频任务 | Manim 场景 Python 源码 | Muse 线路生成源码，网站 Manim worker 渲染 | 成功保存 MP4 |
| `#715` 托勒密定理答疑 | 完整证明、公式和 TikZ 圆内接四边形图 | 网站清理 LaTeX 文档骨架，使用固定模板和 XeLaTeX | 两页 PDF，包含 Muse 生成的辅助点与连线图 |

这些是 2026-12-12 的运行记录。`#715` 的 PDF 和 TikZ 图由 Muse 经反代返回，网站自动排版编译，没有人工补图或手改 PDF。模型答案仍应检查内容正确性，尤其是模型偶尔会在正确证明后附上自相矛盾的边界示例。

### 自己的网站如何接入

- Muse2API 在本机或服务器监听 `18610`，网站后端通过 `Authorization: Bearer <MUSE2API_KEY>` 请求 `POST /v1/chat/completions`。
- 网站的模型线路配置设置 `base_url` 为 `http://127.0.0.1:18610/v1`，模型名使用 `muse-spark`，路由标识保存为 `muse`。
- 给 Muse PDF 请求加上完整 LaTeX 代码块和结束标记约束。反代端等待结束标记与 `\\end{document}`，防止把进度气泡当作完整答案。
- PDF 使用网站维护的模板，固定中文字体、颜色、页眉和页面参数。只把 Muse 正文和 TikZ 代码交给 XeLaTeX。
- 视频请求要求 Muse 返回 Manim 场景代码，服务器提取、验证、渲染、按错误反馈重试。不要把生成 MP4 的职责仅交给聊天文本回复。
- 把 Muse API key、Cookie 与服务器登录态放在服务器密钥配置或环境变量中，限制管理端口访问，并确保 `.env`、浏览器数据目录和 Cookie 文件不进 Git。

若上游 Muse 或 `muse2api` 版本改变了页面 DOM、响应停止按钮或会话行为，需重新跑一次网站端到端的 PDF 与 MP4 任务。健康检查 `/readyz` 只能证明反代进程和账号已就绪，不能代替真实出片验证。

---

## 七、底层补丁：让 `muse-spark` 支持原生多模态识图（OpenAI `image_url`）

### 1. 问题现象与根因
Meta Muse 网页端本身支持上传图片并识别内容，但原版 `muse2api` 在 `/v1/chat/completions` 的 `_content_text()` 中直接把 OpenAI 多模态字段 `{"type": "image_url", ...}` 替换成了纯文本 `"[图片]"`，没有把图片附件传给浏览器，导致模型回复「只看到 `[图片]` 占位符，看不到原图」。

### 2. 一键修复（复用 `muse2api` 内置附件上传通道）
`engine.py` 原本就为文生图/改图实现了 `self._attach_images()`。只需两步即可打通对话识图：
1. 在 `app.py` 提取 `messages` 中的所有 `image_url`（支持 `data:image/png;base64,...` 和公网图片 URL），经 `_prepare_reference_images()` 预处理后透传给 `safe_chat_stream()`；
2. 在 `engine.py` 的 `chat_stream()` 发送文本前调用 `self._attach_images(list(reference_images))`。

本仓库已提供一键补丁脚本 `scripts/patch_muse_vision.py`：

```bash
# 1. 在宿主机 /opt/muse2api 上打补丁
python3 scripts/patch_muse_vision.py /opt/muse2api

# 2. 若容器仅挂载了 /app/data，需同步进容器并重启
docker cp /opt/muse2api/engine.py muse2api:/app/engine.py
docker cp /opt/muse2api/app.py muse2api:/app/app.py
docker restart muse2api
```

### 3. 实测效果
发送含算式 `2026 + 7 = ?` 的 Base64 PNG 图片至 `POST /v1/chat/completions`（`model: "muse-spark"`）：
- **修复前**：返回「图片没有传过来，我这边只看到 `[图片]` 占位符」；
- **修复后**：耗时 **16.69s**，准确识别并返回「图片里的算式是 `2026 + 7 = ?`，计算结果是 `2033`」。

---

## 八、快速验证脚本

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
│   ├── test_muse_api.py           # 账号池 + muse-spark 连通性一键测试脚本
│   └── patch_muse_vision.py       # 一键开启 muse-spark 原生多模态识图（image_url）补丁
└── snippets/
    ├── extract_code.py            # Manim/Python 代码提取（修复首行裸 python 标签）
    └── extract_qa_output.py       # LaTeX PDF 提取（防 KaTeX 破坏 + 代码块提取）
```

## 免责声明
本项目仅记录技术集成方案与个人学习研究过程中的排错经验，不含任何账号凭证或密钥。请遵守相关平台服务条款，合理使用。


---

## ✍️ 逐笔带算手写视频引擎 2.0（`handwrite_engine/`）

本仓库现已内置完整的 **1080p 逐笔手写答题卡 + 逐行音画同步配音引擎**（`handwrite_engine/`）：

- **一次 LLM 产出板书 + 逐行口播**：每条 `text` / `display` / `final` / `sketch` 自带纯中文 `speech` 字段。
- **音频驱动笔迹时间轴（Audio-Driven Retiming）**：4 线程并发调用 MiniMax-Speech 合成每行配音，`ffprobe` 精确测时长，动态微调该行落笔时长至自然手速区间（`0.60x ~ 1.45x`），再用 `ffmpeg adelay + amix (normalize=0)` 毫秒级贴回音轨，实现真正「边写边讲、零漂移」。
- **双音色支持**：内置 `female`（`female-shaonv` 清脆少女音）与 `male`（`male-qn-qingse` 清澈青年音）。
- **护眼死区平滑镜头（`renderer.py`）**：笔尖在画面 `16% ~ 72%` 舒适区书写/画图时镜头完全静止，告别写分式或画椭圆时的上下抖动。
- **3 色手绘示意图（`sketch_strokes.py`）**：支持蓝黑/墨绿/红笔三色手绘坐标系、曲线、圆弧、奇点空心圆、虚线、箭头与手写标注。

### 快速复现宣传片示例（格林公式与奇点挖洞法）

```bash
export MAGPIE_BASE_URL="http://127.0.0.1:3430"
export MAGPIE_API_KEY="sk-your-api-key"
python3 handwrite_engine/examples/promo_green_formula.py promo_green_formula.mp4
```
