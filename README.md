# LocalHub · 本地网站聚合管理系统

把散落在各处的本地小网站集中登记、检测、启动和管理。后端 Python 3 标准库 + **SQLite3**，零第三方依赖；前端原生 HTML/CSS/JS 单页应用。

## 快速开始

```bash
cd local-hub
python server.py                 # 默认 http://127.0.0.1:8787
python server.py --port 9000     # 换端口
```

双击 `scripts/安装开机自启.bat` 即可无黑窗开机自启（写入当前用户「启动」文件夹的 VBS，无需管理员权限）。

| 脚本 | 作用 |
|---|---|
| `scripts/安装开机自启.bat` | 生成隐藏窗口启动器到启动文件夹，并立即启动一次 |
| `scripts/取消开机自启.bat` | 移除开机自启 |
| `scripts/停止服务.bat` | 停止 LocalHub 后端（只杀监听 8787 的进程） |
| `scripts/前台调试运行.bat` | 带控制台窗口运行，方便看报错 |
| `scripts/配置IIS反向代理.bat` | 可选：配置 IIS 反向代理（需管理员 + 额外组件） |

## 功能

- **站点登记**：名称、地址、本地目录、分类、标签、图标/主题色、描述、置顶、自定义排序
- **本地文件夹站点**：不需要 HTTP 服务的纯 html/css/js 文件夹，两种模式任选（见下）
- **批量扫描导入**：给一个父目录，自动找出所有含 `index.html` 的子目录，勾选后批量登记
- **脚本 / Mock 服务**：给根路径和启动指令，选后台或前台窗口运行，可配置停止指令，一键启停与全部停止
- **LocalFavorites 收藏夹模式**：顶栏 switch 一键切换，独立于 LocalHub 站点数据；分组 + 单个网站卡片两层结构，卡片「备忘录」维护账号密码与备忘文本
- **服务托管**：为「必须起 HTTP 服务才能访问」的站点配置启动命令，一键启动 / 停止 / 查看实时日志
- **自动拉起**：勾选「随 LocalHub 开机自启该服务」，后端启动时自动执行启动命令
- **状态检测**：后台定时 HTTP 探测（默认 60 秒），状态灯 + 响应耗时 + 错误信息；支持手动全量检测
- **分类 / 搜索 / 筛选**：分类侧栏、关键词搜索、仅看在线、多种排序
- **工具库**：配置根目录后手动扫描，读取 README、识别 index.html / py 并提示登记为网页或脚本服务（即时读取，不落库）
- **数据管理**：JSON 备份导出 / 导入合并，SQLite 单文件存储，方便迁移
- **访问记录**：记录打开次数

## 本地文件夹站点（没有 HTTP 服务的站点）

新增/编辑站点时选择「站点类型」：

| 类型 | 说明 | 适用场景 |
|---|---|---|
| **本地文件夹 · 内置托管**（推荐） | LocalHub 直接把该文件夹挂到 `/s/<id>/`，自动生成 `http://127.0.0.1:8787/s/<id>/index.html`，**不用启动任何额外服务** | 含 html + 相对路径 css/js 的静态页面；能正常加载资源、不受 `file://` 的 CORS / ES module 限制 |
| **本地文件 · 浏览器直开** | 用系统默认浏览器打开 `file://` 入口文件 | 极简单的单文件页面；含 fetch / ES module 的页面可能受限 |

内置托管会按需读取目录下的文件并返回正确 MIME 类型，支持中文路径、目录穿越防护（403）和自定义入口文件。页面里请用**相对路径**引用资源（`css/style.css`），以 `/` 开头的绝对路径会指向 LocalHub 根目录而无法解析。状态检测对内置托管站点同样有效。

**批量登记**：设置 → 批量导入本地文件夹，填入父目录后扫描，勾选要导入的目录并指定类型/分类即可；已登记过的目录会标记「已登记」跳过。

## Python 脚本 / Mock 服务（快速启动）

新增/编辑站点时选「Python 脚本 / Mock 服务（快速启动）」，配置项：

| 配置项 | 说明 |
|---|---|
| **根路径** * | 启动指令的工作目录，例如 `D:\projects\mock-server` |
| **启动指令** * | 例如 `python mock_server.py --port 9001`、`python -m http.server 9001` |
| **运行方式** | **后台**：隐藏窗口，`PYTHONUNBUFFERED=1`，输出写 `data/logs/site_<id>.log`；**前台**：弹出新控制台窗口直接看输出，日志文件只记录启停事件 |
| **停止方式** | `直接结束进程树 / 关闭窗口`（默认，用 `taskkill /T /F`）；或 `先执行停止指令` 做优雅关闭 —— 执行后若进程仍在会自动强制结束 |
| **停止指令** | 选「先执行停止指令」时填写，在根路径下执行，例如 `python shutdown.py` 或 `curl http://127.0.0.1:9001/shutdown` |
| **访问地址**（可选） | 填了才做 HTTP 状态检测并显示「打开」按钮；不填则状态灯按 PID 显示 运行中 / 未运行 |
| **随 LocalHub 开机自启该服务** | 勾选后 LocalHub 启动时自动执行启动指令 |

卡片上「启动 / 停止」一键操作；徽章行显示**占用端口**（填了「端口」时）、PID 与运行状态。顶栏 ■ 按钮或 `POST /api/stop-all` 一次停止所有服务（前台窗口一并关闭）。LocalHub 正常退出（Ctrl+C）时也会停止全部托管服务。侧栏有「脚本服务」快捷分组可只看这类站点。

## LocalFavorites（独立的网址收藏夹模式）

顶栏品牌名右侧的 **Hub / Favorites** switch 切换两套完全独立的视图；切到 Favorites 后品牌名变为 `LocalFavorites`，顶栏只保留「新增分组 / 新增收藏 / 主题」，站点检测、工具库等 LocalHub 功能全部收起。模式记忆在浏览器 localStorage，也可用 `?mode=fav` 直接打开收藏夹（`&cat=grouped`、`&cat=g:1` 可直达某个分类/分组）。

**两层结构**：分组（`fav_groups`）与单条收藏（`favorites`），数据是独立的 SQLite 表，和 `sites` 表完全隔离。分组名由你自己起，不预设任何维度。

左侧「收藏分类」与右侧视图的对应关系：

| 分类 | 右侧展示 |
|---|---|
| **全部** | 分组视图卡片 + 未分组的收藏卡片；点分组卡片的「进入」可进到该分组内 |
| **分组** | 所有已分组的**单个网站卡片**（扁平视图）；左侧分组列表可点某个分组只看它的卡片 |
| **某个分组** | 该分组内的单个网站卡片，标题为分组名 |
| **未分组** | 不在任何分组内的其他单独收藏卡片 |

- **收藏卡片**：网址、所属分组徽章、有账号 / 有备忘标记、访问次数；按钮「备忘录 / 打开 / 编辑」。
- **备忘录弹窗**：用户名、密码（默认隐藏，可显示 / 复制）、账号备注、多行备忘文本，以及可点击的网址；修改后显式保存。
- **搜索**可命中名称、网址、分组名、用户名、账号备注、备忘文本与标签（不索引密码）；「全部」下搜索时还会带出分组内命中的收藏卡片。
- 删除分组时组内收藏转为「未分组」，不会丢数据；备份 JSON 同时包含 LocalHub 站点与 LocalFavorites 收藏。

> 账号密码以**明文**存在本机 `data/hub.db`，仅用于个人本地速查，不是加密的密码管理器。服务只绑定 `127.0.0.1`，且 `data/` 已被 `.gitignore` 排除，不会进入 Git 仓库；请勿把数据库文件同步到公共网盘或公开位置。

## 工具库（手动扫描本地工具目录）

在「设置 → 工具库」配置根目录（默认 `D:\WorkSpace\dev-tools`），顶栏「工具库」打开面板后点「扫描」：

- 即时读取根目录下 1~2 层子文件夹，显示文件数、最近修改时间与 `README.md` 摘要（可「查看全文」）
- **不保存扫描快照、不写入数据库**，每次扫描都是当前文件系统的真实状态
- 自动识别 `index.html` 与 `*.py`，并给出登记建议：
  - **+ 添加为网页** → 直接登记为内置托管站点，README 摘要自动填入描述
  - **+ 添加为后台服务** / **+ 添加为工具** → 预填脚本站点编辑弹窗（后台隐藏 / 前台窗口），确认端口与访问地址后保存
- 已指向该目录的站点标「已登记」，不再重复提示；也可直接「打开目录」

> 选择「后台服务 / 工具」时会先弹出编辑弹窗而不是直接创建，因为启动指令、端口、访问地址需要你确认一次。

## 启动命令示例

在「编辑站点 → 服务启动配置」中填写：

```
python -m http.server 8080 --directory "D:\sites\my-page"
npx serve -l 3000 D:\sites\vue-demo
npm run dev
python app.py
```

工作目录留空则使用「本地目录」。启动后输出重定向到 `data/logs/site_<id>.log`，停止时用 `taskkill /T` 结束整棵进程树（仅限本系统启动的 PID）。

## 数据存储

- 数据库：`local-hub/data/hub.db`（SQLite3，WAL 模式）
- 日志：`local-hub/data/logs/`（各站点日志 + `hub.log`）
- 表：LocalHub 用 `sites` / `categories` / `settings` / `visits`；LocalFavorites 用独立的 `fav_groups` / `favorites`

## 关于 IIS：可行性结论

**当前机器状态**：W3SVC 服务不存在（IIS 未启用），`C:\inetpub` 目录虽存在但 ARR 与 URL Rewrite 均未安装；启用 Windows 功能需要管理员权限，当前会话被系统拒绝。

**技术结论**：IIS **不能直接运行** Python/Node 应用（只能用 FastCGI/HttpPlatformHandler 之类的桥接，Python 上很不主流）。可行路径是 **IIS 做反向代理**，把请求转发给本机的 Python 后端，但必须额外安装两个微软免费组件：

1. URL Rewrite 2.1 — https://www.iis.net/downloads/microsoft/url-rewrite
2. Application Request Routing (ARR) 3.0 — https://www.iis.net/downloads/microsoft/application-request-routing

`scripts/setup_iis.ps1` 已经写好全部配置（启用 IIS 功能、开启 ARR proxy、创建 8088 端口站点、写入 `web.config` 反代规则），以管理员身份运行 `scripts/配置IIS反向代理.bat` 即可。脚本检测到组件缺失时会给出下载地址并停止，不会自动下载第三方安装包。

**开机启动链条**：IIS 的 W3SVC 服务启用后默认随 Windows 自动启动；Python 后端由启动文件夹的 VBS 拉起。两者都就绪后，访问 `http://localhost:8088/` 即可。

> 建议：如果不需要 IIS 的统一入口 / 域名 / 端口 80，直接用 `http://127.0.0.1:8787` + 开机自启最轻，零管理员权限、零额外组件。

## 安全说明

服务默认只绑定 `127.0.0.1`，不对外暴露；启动命令由你自己填写并以本机用户权限执行，请勿在不可信网络中用 `--host 0.0.0.0` 运行，也不要把管理页公开到公网。LocalFavorites 里的账号密码明文存于本地数据库，只适合本机速查，不要用它存放高敏感凭据。

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/bootstrap` | 一次性返回站点/分类/设置/统计 |
| GET/POST | `/api/sites` | 列表 / 新增 |
| GET/PUT/DELETE | `/api/sites/<id>` | 详情 / 修改 / 删除 |
| POST | `/api/sites/<id>/launch` `/stop` `/restart` `/check` `/visit` | 服务与检测操作 |
| GET/POST | `/api/sites/<id>/logs` `/logs/clear` | 日志 |
| GET/POST/DELETE | `/api/categories` | 分类管理 |
| GET/PUT | `/api/settings` | 设置 |
| GET | `/s/<id>/...` | 文件夹站点的内置静态托管 |
| POST | `/api/scan-folder` | 扫描父目录下含 index.html 的文件夹 |
| POST | `/api/import-folders` | 批量登记文件夹站点 |
| POST | `/api/tools/scan` | 即时扫描工具库目录（README / 入口 / 登记建议） |
| POST | `/api/tools/readme` | 读取某个工具目录的 README 全文 |
| POST | `/api/sites/<id>/open-file` | 用默认浏览器打开 file:// 入口 |
| POST | `/api/sites/<id>/open-folder` | 在资源管理器打开本地目录 |
| GET | `/api/fav/bootstrap` | 一次性返回分组、收藏、统计 |
| GET/POST | `/api/fav/groups` | 分组列表 / 新增 |
| GET/PUT/DELETE | `/api/fav/groups/<id>` | 分组详情 / 修改 / 删除（组内收藏转为未分组） |
| GET/POST | `/api/fav/items` | 收藏列表 / 新增 |
| GET/PUT/DELETE | `/api/fav/items/<id>` | 收藏详情 / 修改 / 删除 |
| GET/PUT | `/api/fav/items/<id>/memo` | 读取 / 保存账号密码与备忘文本 |
| POST | `/api/fav/items/<id>/visit` | 记录打开次数 |
| POST | `/api/stop-all` | 停止全部托管服务（含关闭前台窗口） |
| POST | `/api/check-all` | 全量探测 |
| GET/POST | `/api/export` `/api/import` | 备份 |
| GET | `/api/health` | 健康检查（IIS 反代可用） |
