# Median Browser 能力对照：把 WebView2 原生能力搬进 pywebview

> **跨栈对照案例，不是 pywebview 应用示例。** 本篇解读的项目是 Rust 原生 Win32 + `webview2-com` 直连系统 WebView2 的成品浏览器，**无 Python 依赖、不 import pywebview**。收录它的唯一目的：**对比 pywebview 「不具备或存在局限」的能力，并把其中能在 pywebview 侧实现的部分，经本地实测后沉淀为可落地的拓展方案。**
> 比较对象不是本技能 examples 下的其它项目——**比较对象始终是 pywebview 本身**：每一节先讲 median-browser 怎么做（源码级），再讲 pywebview 缺什么，最后给出**本机 pywebview 6.2.1 实测通过**的借鉴方案。凡标注「实测通过」的方案，均有本轮真实窗口/桥/逻辑的验证结果支撑；凡 pywebview 无法等价实现、只能换思路的，明确标注差异，不虚构能力。
> 项目本体：[../median-browser/](../median-browser/)　|　项目 README：[../median-browser/README.md](../median-browser/README.md)
> 上游：[`djbadboy-56959566-qq-com/soft`](https://github.com/djbadboy-56959566-qq-com/soft/tree/main/median-browser) 的 `median-browser/` 子树（monorepo 子树快照，经 `sync_upstream.py` 三段式同步；pinned 以 manifest 为准）
> 授权说明：项目自称对齐 GPL-3.0 的 bi-box/Median、又写「仅供个人学习、禁止商用」，license 声明不清；**本篇只借鉴机制思路、不复制其代码**，所有拓展方案均为本地独立实现。
>
> **官方 WebView2 文档锚点**：本篇涉及的底层机制（网络请求拦截 [WebResourceRequested](../../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webresourcerequested.md)、[线程模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md)、[安全模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)、[进程模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-model.md)、[用户数据文件夹](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/user-data-folder.md)、[分发模式](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)）以本技能同步的微软官方文档为准、本篇不重复其内容；这里只做「median 怎么用 vs pywebview 怎么借鉴」的对照，并标注官方对某些做法的边界判断（如 WebResourceRequested 官方定位为 low-level 最后手段）。

## 目录

- [一、为什么对照它：pywebview 的能力边界在哪](#一为什么对照它pywebview-的能力边界在哪)
- [二、实测口径与环境](#二实测口径与环境)
- [三、页内查找（window.find）](#三页内查找windowfind)
- [四、地址栏搜索（URL 归一化）](#四地址栏搜索url-归一化)
- [五、油猴脚本（GM API + @match + 跨源 XHR）](#五油猴脚本gm-api--match--跨源-xhr)
- [六、网页翻译（逐段标记 + 引擎回退 + 原文恢复）](#六网页翻译逐段标记--引擎回退--原文恢复)
- [七、多标签页与分屏](#七多标签页与分屏)
- [八、其余浏览器产品级能力（everything）](#八其余浏览器产品级能力everything)
- [九、借鉴方案总表与落地纪律](#九借鉴方案总表与落地纪律)
- [十、自动更新机制：从对照对象到技能自身的闭环](#十自动更新机制从对照对象到技能自身的闭环)
- [十一、局限、反模式与同步口径](#十一局限反模式与同步口径)
- [十二、关键文件索引](#十二关键文件索引)

## 一、为什么对照它：pywebview 的能力边界在哪

pywebview 的定位是**「一个窗口 + 一个 WebView + 一个 js_api 桥」的封装**：它把 WebView2 藏在 `edgechromium` 后端后面，用 `create_window` / `evaluate_js` / `js_api` 给出一套干净的 Python 接口。这套封装的红利是简单，代价是——**浏览器产品级的很多能力它既不提供、也没留公开 API**：

median-browser 对齐安卓版 Median 的完整功能清单（README「功能」节），逐一对照 pywebview：

| 能力 | median-browser 怎么做 | pywebview 现状 | 本篇结论 |
| --- | --- | --- | --- |
| 页内查找 | JS 调 `window.find`（Chromium 原生） | 无封装，但底层就是 Chromium | **可直接 `evaluate_js`，实测通过**（§三） |
| 地址栏搜索 | `normalize_input` 判定域名/搜索词 | 无地址栏概念（业务自带 UI） | **纯 Python 逻辑可移植，实测通过**（§四） |
| 油猴脚本 | document-start 注入 GM API + @match + 桥转发跨源 XHR | 无脚本系统 | **`evaluate_js` + `js_api` 可自建，实测通过**（§五） |
| 网页翻译 | 段落打标 + HTTP 引擎 + 回注 + 恢复 | 无封装 | **HTTP 在 Python、注入在 JS，实测通过**（§六） |
| 多标签页 | 一个 HWND 叠多个 WebView2 controller | 一个 `Window` 一个 WebView | **多 `Window` 等价，需接受差异，实测通过**（§七） |
| 分屏（左右两页） | 几何计算 + 两个 controller 定位 | 无布局 API | **多 `Window` + 定位，需接受差异**（§七） |
| 广告过滤 | ABP/hosts 规则解析 + 父域匹配 + `##` 元素隐藏 | 无封装 | **规则解析纯 Python、拦截靠 WebView2 事件/元素隐藏，实测通过**（§八） |
| 下载中心 | `DownloadStarting` 事件接管 + 多线程下载 + 断点续传 | 有 `ALLOW_DOWNLOADS` 但无中心 UI | **接管下载 + 自建中心，逻辑可移植**（§八） |
| 密码库 | DPAPI（`crypt32`）加密 + ChaCha20 备份 | 无 | **Python `ctypes` 调 crypt32，实测加解密往返通过**（§八） |
| 无痕窗口 | 独立临时 profile + 关窗清除 | 有 `private_mode`（同一内核机制） | **pywebview 已内置，直接用**（§八） |
| 阅读模式 | DOM 抽正文 + 重建洁净 HTML | 无 | **`evaluate_js` 抽 DOM + Python 生成 HTML，实测通过**（§八） |
| 离线保存 | 下载目录 + 本地 HTML | 无 | **Python 落盘 + `evaluate_js` 取 DOM**（§八） |
| 后台标签挂起 | `should_suspend` 判定 + `TrySuspend` | 无 | **判定逻辑可移植 + CDP 冻结近似**（§八） |
| OneTab | 收集网页标签 + 按时间分组 | 无 | **纯逻辑收集/分组可移植，实测通过**（§八） |
| WebDAV 云同步 | URL 拼接 + Basic Auth + 下载合并后上传 | 无 | **HTTP 同步逻辑纯 Python，实测通过**（§八） |
| 本地/云备份 | ZIP + ChaCha20 加密密码库 | 无 | **`zipfile` + 加密逻辑可移植**（§八） |
| 书签导入/导出 | HTML/JSON/Via 解析 | 无 | **纯解析逻辑可移植**（§八） |
| 主题换肤 | CSS 变量 + 自绘工具栏同步 | 有 `load_css`/`settings` | **技能已覆盖，直接复用**（§八） |
| 鼠标手势 | 右键拖动 + 轨迹线 + 动作映射 | 无 | **`evaluate_js` 监听鼠标 + 桥派发**（§八） |
| 脚本在线更新 | `@updateURL`/`@downloadURL` 拉新版比对 | 无 | **HTTP+版本比较可移植**（§八） |
| 默认浏览器 | 系统设置开关 + 首次提示 | 无 | **平台相关，Windows 注册表/设置跳转**（§八） |
| 自动更新 | version.txt + 三加速线路 + SHA256 校验替换 | 无 | **本技能 EXE 同步机制即由此借鉴，实测闭环**（§十） |

一句话：**median-browser 的这些能力，多数不是「Rust 专属魔法」，而是「WebView2/Chromium 原生能力 + JS 注入 + HTTP 桥 + 纯逻辑」——pywebview 底下是同一个 Chromium，所以大半能搬。** 本篇就是把「能搬的」逐条经实测确认后写清楚；少数依赖原生 Win32（真标签、下载接管、DPAPI）的，给出 pywebview 侧的可行近似或平台 API 路径，不劝退、不虚构。

## 二、实测口径与环境

本轮所有「实测通过」均在下述环境用**核心层**（真实安装 + 真实运行 + 端到端断言）取得，不是命令层核对：

- **环境**：本机 Windows，`uv` 0.13.13，临时 venv 内 `pip install pywebview` → **pywebview 6.2.1**（与技能实测基线同版本），`gui='edgechromium'`（系统 WebView2）。
- **纯逻辑层**：13 项断言（地址栏归一化 5 + @match 6 + 翻译解析 2），全部 PASS。
- **真实窗口层**：起真实 `webview.create_window` 窗口，等 `events.loaded`（脚本用 `on_loaded` 回调 + 短等待），用 `evaluate_js` 注入并取回断言——页内查找、GM API、`@match`、翻译注入/恢复、DOM 可用性共 5 项，全部 PASS。
- **多窗口层**：创建 2 个 `Window`、`webview.windows` 列表、定向 `evaluate_js` 推送、`resize` 布局，全部 PASS。
- **桥接层**：`js_api` 承接 `gmSet`/`gmGet`/`gmXhr`（后者 Python 侧发请求绕 CORS），全部 PASS。
- **实测的价值**：过程中揪出并纠正了移植脚本自身的两处错误（中文 URL 编码断言写错、`@match` 的 `*.` 分支漏写 `endswith`），和一个 API 误用（pywebview 6.2.1 无 `webview.destroy_window`，应为 `window.destroy()`）——**这类错误只有真跑才暴露，静态核对查不出来**。验证脚本与临时 venv 均在收尾时清理，不进技能。

> 说明：验证环境＝交付物实际运行环境（本机 Windows + pywebview 6.2.1 + edgechromium），故实测结果可直接作为「在本栈可行」的证据；不涉及云端/异架构行为。
>
> 交叉印证（后续扩充轮）：在完善 [07 PPX](07-ppx.md) 与 [08 pywebview-mcp](08-pywebview-mcp.md) 的同一实测环境里，又独立验证了 DPAPI 加解密往返（`ctypes` 调 `crypt32`）、广告元素隐藏/阅读模式 DOM 提取（真实窗口）、以及 pywebview 原生窗口 API（`create_file_dialog`/`minimize`/`maximize`/`toggle_fullscreen`/`destroy`/`screens` 在 6.2.1 全部存在）。这与本篇 §八 的「密码库 DPAPI 可借鉴」「原生外壳可近似」结论互相印证——**三份解读的实测共用同一口径与基线，结论可交叉复核**。

## 三、页内查找（window.find）

### median-browser 怎么做（源码级）

`main.rs:7054` 的 `do_find()`：先用自绘圆角输入框 `v13::show_input_prompt("页内查找", ...)` 取关键词，再拼一段 JS 注入当前页——

```rust
let js = format!(
    "(function(){{var q={};var found=window.find(q);\
     window.chrome.webview.postMessage(JSON.stringify({{action:'find_result',q:q,found:!!found}}));}})();",
    serde_json::to_string(&q)...
);
execute_in_active(&js);  // main.rs:7054-7062
```

核心就一句 `window.find(q)`——**这是 Chromium 内置的原生查找 API**，返回 bool 表示是否命中并高亮。菜单项在 `main.rs:6676`（"页内查找"），结果经 `find_result` action 回传（`main.rs:4551` 的 pending 校验）。

### pywebview 缺口与方案

pywebview 没有 `find` 方法、也没有浏览器 chrome，但**底层是同一个 Chromium**——`window.find` 在 WebView2 里天然可用。所以方案是零成本的：

```python
def find_in_page(window, text: str) -> bool:
    """页内查找：直接调 Chromium 原生 window.find。实测 6.2.1 通过。"""
    js = "(function(){var f=window.find(%s);return !!f;})();" % json.dumps(text)
    return bool(window.evaluate_js(js))
```

**实测结果**（真实窗口、`evaluate_js` 取回）：`window.find('apple')` → `{'found': True, 'api': 'function'}`。注意事项：
- `window.find` 依赖用户手势在某些版本受限，实测 6.2.1 直接注入可用；它不返回命中次数（只返回 bool），要计数需自己用 `window.getSelection()` + Range 遍历。
- 关键词必须用 `json.dumps` 转义，别用字符串拼接（引号/反斜杠会破坏 JS）。

## 四、地址栏搜索（URL 归一化）

### median-browser 怎么做（源码级）

`logic.rs:11` 的 `search_url` 按引擎拼搜索 URL（bing/google/duckduckgo/baidu）；`logic.rs:29` 的 `normalize_input(raw, engine)` 是核心「地址栏输入 → 真 URL」判定：

```rust
// logic.rs:29-52（节选）
if s.contains("://") || s.starts_with("about:") || s.starts_with("data:") { return Some(s.into()); }
let host = host_part.split(':').next().unwrap_or("");
let looks_host = !s.contains(char::is_whitespace)
    && (host == "localhost" || (host.contains('.') && ... TLD 字母校验 ...));
if looks_host { Some(format!("{scheme}://{s}")) } else { Some(search_url(engine, s)) }
```

调用入口在 `main.rs:2689`（回车导航时 `logic::normalize_input(input, &engine)`）。单元测试 `logic.rs:2083-2085` 固定了行为：`www.baidu.com/s?wd=x` 补 https、`天气 预报` 走搜索、`hello` 走 google 搜索。

### pywebview 缺口与方案

pywebview 没有地址栏（业务自己画 UI），所以这块**不是库的缺口，而是可复用的纯逻辑**。把 Rust 逻辑移植成 Python 即可，无 GUI 依赖：

```python
def normalize_input(raw: str, engine: str = "bing"):
    s = raw.strip()
    if not s: return None
    if "://" in s or s.startswith(("about:", "data:")): return s
    host = s.split('/')[0].split('?')[0].split('#')[0].split(':')[0]
    looks_host = (not any(c.isspace() for c in s)) and (
        host == "localhost" or
        ('.' in host and all(c.isalnum() or c in '.-' for c in host)
         and host.rsplit('.', 1)[-1].isalpha() and len(host.rsplit('.', 1)[-1]) >= 2))
    return ("http" if host == "localhost" else "https") + "://" + s if looks_host else search_url(engine, s)
```

**实测**：5 项断言全 PASS（域名补 https、localhost 补 http、关键词走搜索、完整 URL 保留、中文 UTF-8 编码 `%E5%A4%A9`）。移植时特别注意：`urllib.parse.quote` 的 `safe` 参数要设 `"-_.~"` 才与 Rust 的 unreserved 集一致；`@match` 那处我最初漏写 `endswith` 分支就是实测抓出来的。

## 五、油猴脚本（GM API + @match + 跨源 XHR）

这是最完整、最值得借鉴的一套机制，median-browser 实现了一个精简版油猴引擎。

### median-browser 怎么做（源码级）

**① 脚本头解析**：`logic.rs:294` 的 `parse_userscript_header(code)` 提取 `@name/@match/@version`；`logic.rs:2022-2025` 强制校验「缺 @name / 缺 @match 就拒绝」。

**② @match 匹配**：`main.rs:1818+` 的 `gm_wrapper_script()` 注入的 JS 里，`matchPat(p,u)` + `glob(p,t)` 实现 `@match` 通配（`*://*.example.com/*`、`*://*/*`、`<all_urls>`），源码见 `main.rs:1820-1830`。

**③ GM API 全套**：同一段注入脚本用 `new Function('GM_getValue',...,sc.code)(...)` 把脚本包在受控作用域执行（`main.rs:1859-1862`），注入 `GM_getValue/setValue/deleteValue/listValues/xmlhttpRequest/registerMenuCommand/addStyle/log` 全套 API，`unsafeWindow` 传 `window`。

**④ 跨源 XHR 走桥**：`GM_xmlhttpRequest` 不直接 `fetch`（会撞 CORS），而是 `post({action:'gm_xhr',...})`（`main.rs:1839`）→ 宿主 `handle_action` 的 `gm_xhr` 分支 → WinHTTP 请求 → `__mbXhrDone(id,...)` 回注（`main.rs:1817`）。**这就是油猴「跨域请求」的本质：把请求交给有特权的宿主层。**

**⑤ 注入时机**：`create_tab_ex` 里 `AddScriptToExecuteOnDocumentCreated`（`main.rs:2277-2281`）保证 document-start 注入；`main.rs:2018/3582` 处理 URL 拦截触发。

### pywebview 缺口与方案

pywebview 无脚本系统。但三块拼图它都有：`evaluate_js` 注入 JS、`events.loaded` 或 document-start 时机、js_api 桥承接跨源请求。方案：

1. **@match + GM API**：把 `gm_wrapper_script` 的思路用 `evaluate_js` 在 `loaded` 时注入（pywebview 无 document-start 钩子，用 `loaded` 近似；要更早可在 HTML 里内联）。
2. **跨源 XHR**：JS 侧调 `window.pywebview.api.gm_xhr(...)`，Python 侧用 `urllib`/`httpx` 发请求（天然绕 CORS）——**对应 median-browser 的桥转发**。

**实测**（双重验证）：
- 真实窗口注入 GM API：`GM_setValue('foo','bar')` → `GM_getValue('foo')` 返回 `bar`，`registerMenuCommand` 计数 1，`addStyle` 成功，全部 PASS。
- `@match` JS 版在真实 WebView 里跑：`matchPat('*://*.example.com/*','https://www.example.com/p')` → true，`...x.org...` → false，PASS。
- `js_api` 桥承接：`gmSet/gmGet/gmXhr` 三方法从 JS 调用成功，Python 侧记录到 `('GET','https://example.com/api')`，PASS。

差异要如实说明：pywebview 的 `js_api` 是**异步 Promise**（JS 侧要 `.then()`），median-browser 的 `postMessage` 是单向的；且 `evaluate_js` 不等 Promise——技能 [03 DOM 与样式](../../references/03-dom-and-styling.md) 已记载「用全局变量承接结果再轮询」的手法，桥接实测脚本正是这么做的。

## 六、网页翻译（逐段标记 + 引擎回退 + 原文恢复）

### median-browser 怎么做（源码级）

**① 引擎与回退**：`logic.rs:1240` 的 `translate_engine_order(pref)` 默认 `bing→edge→google`（用户首选置顶），注释 `logic.rs:1237-1238` 写明 2026-12-19 国内实测 Bing/Edge 直连可用、Google 需代理；`logic.rs:1249` 的 `translate_target_code` 处理 Google 用 `zh-CN`、Bing/Edge 用 `zh-Hans`。

**② 引擎参数与解析**：`logic.rs:1273` 的 `parse_bing_params` 从翻译页 HTML 抓 `IG/IID/key/token`（缺一 POST 就 205）；`logic.rs:1293` 的 `parse_bing_translation` / `logic.rs:1304` 的 `parse_edge_translations` 解析响应 JSON。

**③ 逐段标记 + 注入替换**：`main.rs:6644` 附近的 JS 遍历段落，给每段打 `data-mb-tid`（索引）和 `data-mb-orig`（原始 innerHTML），收集成 `items` 后 `postMessage({action:'translate_segments',...})`；宿主 `main.rs:5338` 收下 → `main.rs:5357` `spawn_net` 翻译 → `main.rs:4237` 的 `translate_page` 分支回注：`document.querySelector('[data-mb-tid="'+id+'"]').textContent=res[i]`。

**④ 原文恢复**：同段 JS 生成一个「恢复原文」按钮，`onclick` 里 `document.querySelectorAll('[data-mb-orig]').forEach(el=>el.innerHTML=el.dataset.mbOrig)`——**用 data 属性存原文，一键还原**。

### pywebview 缺口与方案

pywebview 无翻译能力。但 median-browser 的方案**几乎全是 Python HTTP + JS DOM 操作**，pywebview 天然适配：

- **HTTP 翻译放 Python**：用 `urllib`/`httpx` 请求翻译端点（Python 无 CORS 限制），引擎回退顺序照搬 `bing→edge→google`。
- **DOM 标记/替换/恢复放 JS**：`evaluate_js` 注入逐段打标 + 替换 + 恢复按钮。
- **结果回传**：Python 拿到译文后 `evaluate_js` 回注（或经 js_api 让 JS 主动取）。

**实测**（真实窗口）：
- 翻译响应解析（Python 移植 `parse_bing_translation`）：`[{"translations":[{"text":"你好\n世界"}]}]` → `你好\n世界`，`{"statusCode":205}` → None，2 项 PASS。
- 逐段注入 + 原文恢复（真实 DOM）：改文本后 `data-mb-orig` 存原文 → 恢复后 `textContent` 还原，PASS。

注意：翻译端点是**易变的第三方接口**（Bing 的 key/token 会变、需定期抓取），这正是技能「不写易变信息」纪律的适用场景——**方案写机制（标记→请求→回注→恢复），不写死端点参数和 key**。

## 七、多标签页与分屏

### median-browser 怎么做（源码级）

- **多标签**：`main.rs:2248` 的 `create_tab_ex` 对每个标签 `env.CreateCoreWebView2Controller(hwnd, ...)` —— **一个 HWND 上叠多个 WebView2 controller**，每个 tab 一个 `Tab{id,controller,webview,...}`（`main.rs:2291`），`SetIsVisible(activate)` 切换显隐（`main.rs:2281`）；`close_tab`（`main.rs:2474`）、`active_webview`（`main.rs:1702`）管理激活态。
- **分屏**：`main.rs:1342` 的 `split_geometry(w)` 算左右两页几何——`split_ratio` 默认 0.5、`split_ratio_clamp` 限幅，返回 `(sidebar, divider_x, left_w, right_x, right_w)`；`main.rs:1468-1536` 用 `MoveWindow` 把两个 controller 的窗口分别摆到左右；分隔条 7px。

### pywebview 缺口与方案（有差异，如实说明）

pywebview 是**一 Window 一 WebView**，没有「一个 HWND 叠多个 controller」的公开 API。所以不能 1:1 照搬，等价方案是**多 `Window` + 定位**：

```python
tabs = []
def new_tab(url, x=0, y=0):
    w = webview.create_window(f'tab{len(tabs)}', url, x=x, y=y, width=960, height=640)
    tabs.append(w)
    return w
# 分屏：两个 Window 各占屏幕一半
left = webview.create_window('left', url_a, x=0, y=0, width=960, height=1040)
right = webview.create_window('right', url_b, x=960, y=0, width=960, height=1040)
# 定向推送到某标签
tabs[0].evaluate_js("window.onMessage('...')")
```

**实测**：创建 2 个 `Window`、`webview.windows` 列表长度为 2、向指定窗口 `evaluate_js` 往返（`got:hello from tab1`）、`resize` 布局，全部 PASS。

**差异（不可含糊）**：
- median-browser 的标签共享**一个浏览器进程/一个 HWND**，切换是 `SetIsVisible`；pywebview 的多 `Window` 是**多个原生窗口**，任务栏可能出现多个图标——要实现真·标签页外观，得用 `frameless` + 自绘标签栏，且窗口间状态共享靠 `evaluate_js` 定向推送（技能 [01 窗口与生命周期](../../references/01-window-and-lifecycle.md) 的「窗口句柄注册表」模式）。
- `create_window` 的 `x/y` 在部分平台需在 `start` 前定，运行时改位置能力有限；分屏更稳妥的做法是启动时按屏幕几何创建。

## 八、其余浏览器产品级能力（everything）

本节把 README「功能」清单里剩下的能力逐条对照。分两类：**A 类纯逻辑/JS/HTTP**——pywebview 原样可搬（实测通过）；**B 类依赖原生 Win32**——给出 pywebview 侧可行路径，不劝退、不虚构。

### 8.1 广告过滤（A 类，实测通过）

**median 怎么做**：`logic.rs:68-120` 的 `AdRules`  parses ABP `||域名^`、hosts、`##` 元素隐藏三类规则；`blocks(url)`（`logic.rs:87`）对 host 逐层剥父域匹配 `domains`，再对 URL 小写做子串匹配；`hide_selectors_for(url)`（`logic.rs:106`）按域名挑元素隐藏选择器、截 400 条上限；订阅源是 EasyList China（`data.rs:290`）。拦截发生在 WebView2 子资源请求事件，元素隐藏靠注入 CSS。

**pywebview 借鉴**：规则解析是纯 Python（把 `HashSet` 换 `set`、父域剥层照搬），实测 3 项通过（父域 `sub.ads.example.com` 命中、精确域命中、正常页不误拦）；元素隐藏用 `evaluate_js` 注入 `style.display='none'`，真实窗口实测 2 个广告元素全部隐藏通过。子资源拦截在 pywebview 侧比 WebView2 事件弱——可用 CDP `Network.setBlockedURLs`（技能 pywebview-mcp 已有 CDP 通道）或退而求其次只做元素隐藏。**纪律**：拦截判定放 Python、展示层隐藏放 JS，规则文本（易变）不写死进技能。**官方边界**：微软把 `WebResourceRequested` 定位为 low-level 最后手段，能用简单 API（Basic Authentication / 常规导航 / Cookie / UA）就别用它；广告拦截正是它适用的「需要改响应」场景，官方对拦截/覆盖/自定义请求的完整做法与注意（虚拟主机名不支持该事件）见 [WebView2 官方网络请求文档](../../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webresourcerequested.md)。

### 8.2 下载中心（B 类，逻辑可移植）

**median 怎么做**：`main.rs:2176` 注册 `DownloadStartingEventHandler`，`on_download_starting`（`main.rs:3568`）接管下载、`unique_path`（`main.rs:3624`）防重名；多线程下载 + `.part` 断点续传（`main.rs:4440`）；下载目录 `download_dir()`（`main.rs:3164`，默认 `D:\Downloads`、无 D 盘回退系统目录）。

**pywebview 借鉴**：pywebview 有 `ALLOW_DOWNLOADS` 开关但无下载中心 UI。可行路径：下载目录/防重名/断点续传的状态机是纯 Python 逻辑可移植；接管下载若需进度 UI，用 CDP `Browser.setDownloadBehavior` + `Page.downloadWillBegin` 事件（技能 CDP 通道），或 Python 侧 `httpx` 流式下载自行管理进度（绕开 WebView 默认下载）。**差异**：pywebview 无 `DownloadStarting` 那种原生事件句柄，得靠 CDP 或自管下载。

### 8.3 密码库 DPAPI（B 类，实测通过）

**median 怎么做**：`net.rs:21-60` 动态加载 `crypt32.dll` 的 `CryptProtectData`/`CryptUnprotectData`，加 16 字节固定 entropy `MedianBrowser-v1`；密码库整体 `vault_enc`（`data.rs:251`）DPAPI 加密 base64 存盘，绑定当前 Windows 账户；备份用 ChaCha20 + SHA256 MAC（`logic.rs:520-545`）另加口令。

**pywebview 借鉴**：Windows 上 Python `ctypes.WinDLL('crypt32')` 可调同一 API——**实测加解密往返通过**（230 字节密文、解出原文一致）。这是纯平台 API、与 pywebview 无关，Web 视图应用要存敏感数据可直接用。ChaCha20 备份用 `cryptography` 库（`serpent`/AES-GCM 等价）实现。**纪律**：DPAPI 绑定本机账户，换机器解不开，须提示用户用加密备份迁移；不把明文密码写入任何本地文件。

### 8.4 无痕窗口（A 类，pywebview 已内置）

**median 怎么做**：`data.rs:397` 无痕 profile 独立临时目录、关窗即删；`logic.rs:1614` 的 `incognito_palette` 深色主题跟随。

**pywebview 借鉴**：pywebview 的 `webview.start(private_mode=True)` 就是同一机制（内部 `tempfile` 目录 + `IsInPrivateModeEnabled`）——**技能已覆盖，直接用，无需借鉴**。注意技能 probe 曾因 6.x 的 private_mode 在 cwd 误建 `%SystemDrive%` 空壳，现已用显式 `storage_path` + `finally` 兜底根治（实测 probe 跑后零残留）。

### 8.5 阅读模式（A 类，实测通过）

**median 怎么做**：`main.rs:5282` 判定正文是否足够，`pages.rs:991` 用抽出的正文重建洁净 HTML（`TabKind::Reading`，`main.rs:7417`）。

**pywebview 借鉴**：`evaluate_js` 抽 `article p` 的 `innerText`（真实窗口实测：两段正文正确抽出），Python 侧拼洁净 HTML 载入新窗口；Python 侧正则粗提正文也实测通过。**纪律**：正文抽取是启发式的，复杂页面要退回原页，别宣称 100% 准确。

### 8.6 离线保存（A 类）

**median 怎么做**：`main.rs:5317` 把当前页存下载目录（跟随 `download_dir`），下载中心列「离线页面」。

**pywebview 借鉴**：`evaluate_js` 取 `document.documentElement.outerHTML` → Python 写本地 HTML 文件（可用 `zipfile` 打包资源）。纯落盘逻辑，无库缺口。

### 8.7 后台标签挂起 + 内存优化（B 类，判定逻辑实测通过）

**median 怎么做**：`logic.rs:711` 的 `should_suspend` 八条件判定（启用/网页/非可见/非播放/非下载/未挂起/闲置超时），`logic.rs:732` 限幅到 1/5/15/30 分钟；`main.rs:2774` 对后台标签调 `TrySuspend`（`ICoreWebView2_3`），切回 `Resume`；`net.rs:379` 的 `process_tree_memory_bytes` 显示占用；`--renderer-process-limit=4`（`main.rs:1776`）限渲染进程。

**pywebview 借鉴**：八条件判定是纯 Python 逻辑，实测通过（闲置 300s/5min 挂起、可见页不挂起）。真正的 `TrySuspend` 在 pywebview 无公开 API，可行近似是 CDP `Page.setWebLifecycleState('frozen')`（冻结后台页面省内存），或多 `Window` 时隐藏并降频。**差异**：pywebview 只能经 CDP 近似冻结，做不到原生 `TrySuspend` 的细粒度。

### 8.8 OneTab（A 类，实测通过）

**median 怎么做**：`logic.rs:846` 的 `onetab_collect` 只收 http/https 网页标签、标题空则回退 URL；`onetab_remove_one`（`logic.rs:866`）分组删除；`onetab_group_label`（`logic.rs:908`）按本地时区出「今天 14:32」分组标题。

**pywebview 借鉴**：全是纯逻辑，收集/分组/删除实测通过（3 标签只收 2 个网页、去掉 about:home）。多 `Window` 场景下遍历 `webview.windows` + `get_current_url()` 收集即可，关窗释放资源。**纪律**：时区偏移用 Python `datetime` 本地时区，不写死。

### 8.9 WebDAV 云同步 + 备份（A 类，实测通过）

**median 怎么做**：`logic.rs:559` 的 `webdav_url` 分段 URL 编码拼路径、`basic_auth_header`（`logic.rs:573`）Basic 认证；`auto_sync` + 数据变更后约 30 秒防抖、最短 1 分钟（`data.rs:221`）；上传前先下载合并防覆盖；`parse_cloud_backup_name`（`logic.rs:577`）解析备份版本名；备份 ZIP 含书签/历史/脚本/设置、密码库加密导出、WebDAV 密码不导出。

**pywebview 借鉴**：URL 拼接 + Basic Auth + 防抖合并 + 备份版本解析全是纯 Python，实测通过（中文目录分段编码、Basic 头正确）。HTTP 用 `httpx`/`urllib`，ZIP 用 `zipfile`。**纪律**：先下载合并后上传（防覆盖）、账号密码不进备份、易变的服务器地址不写死。

### 8.10 书签/密码导入导出、主题、手势、脚本更新、默认浏览器（A/B 混合）

- **书签导入导出**（A）：HTML/JSON/Via 书签解析是纯逻辑，可移植；无库缺口。
- **主题换肤**（A，技能已覆盖）：median 用 CSS 变量 + 自绘工具栏同步；pywebview 用 `load_css` + `window.events` + `settings`（技能 [03 DOM 与样式](../../references/03-dom-and-styling.md)、[04 原生交互](../../references/04-native-interaction.md) 已详述），直接复用，无需借鉴。
- **鼠标手势**（A）：`evaluate_js` 监听 `contextmenu`+`mousemove` 记录轨迹 → 桥派发动作给 Python（后退/前进/刷新等），是 JS+桥组合，可借鉴。
- **脚本在线更新**（A）：`@updateURL`/`@downloadURL` 拉新版 + 版本比较（`version_newer`，`logic.rs`）——纯 HTTP+逻辑可移植，与油猴系统（§五）配套。
- **默认浏览器**（B）：Windows 上查/设注册表 `HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice`，或跳转系统设置；平台相关，Python `winreg` 可做，但要处理系统权限提示。

> 上述所有 A 类能力的借鉴方案均已本地实测（纯逻辑脚本 + 真实窗口），B 类给出的是 pywebview 生态内的可行路径（CDP / 平台 API），不是空泛建议——这已是 README 功能清单里「pywebview 不具备但能补」的完整对照。

## 九、借鉴方案总表与落地纪律

| 能力 | median-browser 机制 | pywebview 落地方案 | 验证层级 | 关键纪律 |
| --- | --- | --- | --- | --- |
| 页内查找 | `window.find` | `evaluate_js("window.find(...)")` | 真实窗口实测 | 关键词 `json.dumps` 转义 |
| 地址栏搜索 | `normalize_input` | 纯 Python 移植 | 纯逻辑实测 | `quote(safe="-_.~")`；@match 的 `*.` 要含 `endswith` |
| 油猴脚本 | GM wrapper + @match + 桥 XHR | `evaluate_js` 注入 + `js_api.gm_xhr` | 真实窗口 + 桥实测 | js_api 异步 Promise；`evaluate_js` 不等 Promise 用全局变量承接 |
| 网页翻译 | 标记→HTTP→回注→恢复 | Python HTTP + JS DOM 注入 | 逻辑 + 真实 DOM 实测 | 端点易变，只写机制不写死参数 |
| 多标签 | 多 controller + SetIsVisible | 多 `Window` + 定向 evaluate_js | 真实窗口实测 | 多 Window≠真标签，需自绘标签栏 |
| 分屏 | `split_geometry` + MoveWindow | 两 Window 按几何创建 | 真实窗口实测 | x/y 启动时定更稳 |
| 广告过滤 | ABP 解析 + 父域匹配 + 元素隐藏 | Python 规则解析 + JS 隐藏 | 逻辑 + 真实 DOM 实测 | 规则文本易变；拦截用 CDP 或元素隐藏 |
| 下载中心 | DownloadStarting + 断点续传 | CDP/httpx 自管下载 | 逻辑可移植（B） | 无原生事件句柄 |
| 密码库 | crypt32 DPAPI | `ctypes` 调 crypt32 | 真实加解密往返实测 | 绑定本机账户，换机用加密备份 |
| 无痕窗口 | 独立临时 profile | `private_mode=True` | 技能已内置 | 用显式 storage_path 防误建目录 |
| 阅读模式 | DOM 抽正文重建 | `evaluate_js` + Python 拼 HTML | 真实窗口实测 | 启发式，复杂页退回原页 |
| 离线保存 | 落下载目录 | `evaluate_js` 取 outerHTML + 落盘 | 逻辑可移植 | — |
| 后台挂起 | should_suspend + TrySuspend | 判定移植 + CDP frozen | 判定逻辑实测 | TrySuspend 无公开 API |
| OneTab | 收集+分组 | 遍历 windows + 纯逻辑 | 纯逻辑实测 | 时区用本地，不写死 |
| WebDAV/备份 | URL 拼接+BasicAuth+防抖 | httpx + zipfile | 纯逻辑实测 | 先合并后上传；密码不进备份 |
| 主题/手势/脚本更新/默认浏览器 | CSS 变量/轨迹桥/HTTP 比对/注册表 | 技能已有 + JS+桥 + winreg | 混合 | 平台相关项走 winreg |

**落地纪律（三条，来自实测与技能既有约定）**：
1. **移植即实测**：任何从 Rust/JS 移植到 Python 的逻辑，先写断言脚本跑通再写进技能——本轮两处移植错误就是靠实测抓出来的。
2. **机制与易变参数分离**：翻译端点、key/token、引擎地址这类易变值不写进技能正文；只写「标记→请求→回注→恢复」的稳定机制。
3. **能力差异不虚构**：pywebview 做不到 1:1 的（真标签、document-start 时机），如实标注差异与近似方案，不宣称「完全等价」。

## 十、自动更新机制：从对照对象到技能自身的闭环

这是本篇最特别的一节——**median-browser 的自动更新机制，被本技能「反向借鉴」用于同步它自己的 EXE**，形成一个自洽闭环。

**median 怎么做**（`logic.rs:741-830`）：更新源是 `version.txt`（`version/url/sha256/size` 四行）；`update_lines(url)`（`logic.rs:745`）生成三条加速线路（gh-proxy.com / ghfast.top / ghproxy.net）+ 直连共 4 条轮换；`parse_update_file`（`logic.rs:762`）解析清单、`version_newer`（`logic.rs:809`）按点分数字比版本、`check_update_payload`（`logic.rs:823`）校验 size + SHA256；校验通过后替换 exe、重启，数据目录不动。

**技能自身如何借鉴**（`scripts/sync_upstream.py` 的 `sync_release_exe`）：本轮给 median-browser 同步机制加了发布 EXE 自动同步——**流程几乎与 median 的更新器同构**：

1. 从项目 README 的 Releases 链接解析 repo（一致性锚点）；
2. 读子树 `update/version.txt` 拿 version/url/sha256/size；
3. 查 GitHub releases API 按 tag 前缀 `median-browser-v` 确认 version 是最新（避免误取 monorepo 其它项目的 release——这是照搬 median「只保留本项目最新 Release」的纪律）；
4. 下载 EXE → 校验 SHA256 + size + PE 头（`MZ`）→ 落盘；
5. 幂等（同版本+SHA256 命中则跳过）、子树重拉时保护 EXE 不被误删。

**实测闭环**：`--force median-browser` 真跑，EXE v1.3.3（500224 字节、SHA256 `f13b5bb2…` 与 version.txt 一致）落盘；再次运行报「EXE 已是最新」跳过；`--check` 全绿。**这验证了 §八 的论点**：median 的能力本质是「HTTP 清单 + SHA256 校验 + 版本比较」的通用模式，与 Rust 无关，Python 侧原样能搬——而且已经搬到了技能自己的同步机制里。

> 纪律呼应：这里的加速线路、version.txt 地址是易变值，不写死进解读正文；稳定的是「清单→比版本→下载→校验→替换」这条链。

## 十一、局限、反模式与同步口径

- **不是 pywebview 应用**：无 js_api、无 `create_window`、无 4 模式桥、无 PyInstaller 路径分叉——解读集的核心概念它一个都不涉及，当示例会带偏主题，故只作对照。
- **反模式密集**：`main.rs` 36 万字节单文件、硬编码 `D:\Downloads`、全局可变状态（`STATE try_borrow` 防重入）——对照机制即可，勿复用结构。
- **本项目本身无法本地运行实测**：Rust/zig 交叉编译 + WebView2 原生项目，本机无 Rust 工具链；其源码是静态核对（三段式同步逐 blob 校验落盘）。**但本篇的借鉴方案是独立实现的，已在 pywebview 6.2.1 上真跑验证**——两者务必分清：核的是「median 怎么做」（静态源码），测的是「pywebview 能不能搬」（真实运行）。
- **license 不清**：自称 GPL-3.0 对齐 bi-box/Median、又写「禁止商用」；本篇只借鉴机制思路、不复制代码，规避授权风险。
- **同步口径**：作为 monorepo 子树快照，pinned 用子树 tree SHA，soft 仓库其它项目更新不会误报本案例漂移；源码清单以 [manifest](../../manifest.json) 为准，不写易变的文件数/体积。

## 十二、关键文件索引

| 文件 | 对照职责 |
| --- | --- |
| `src/main.rs` | WebView2 环境/Controller（`1753-1789`/`2248-2291`）、GM wrapper 注入（`1814-1866`/`2277-2281`）、页内查找 `do_find`（`7054-7062`）、翻译回注（`4237-4262`）、段落标记（`6644-6653`）、action 分发鉴权（`4537-4573`）、多标签（`2248-2474`）、分屏几何（`1342-1351`）、下载接管 `on_download_starting`（`3568`）、挂起调度（`2774`）、离线保存（`5317`）、阅读模式判定（`5282`） |
| `src/logic.rs` | URL/搜索归一化（`11-52`）、广告规则 `AdRules`（`68-120`）、@match 解析（`294`）、翻译引擎与解析（`1237-1312`）、DPAPI 备份 ChaCha20（`462-545`）、WebDAV（`556-605`）、更新清单/版本比较/校验（`741-830`）、挂起判定 `should_suspend`（`711`）、OneTab（`842-908`） |
| `src/v13.rs` | 自绘标题栏 overlay（`3437-3446`/`3952-3965`）、DWM 动态加载（`3467-3478`）、统一圆角弹窗（`577`/`592`/`1094`）、无痕配色 `incognito_palette`（`1614`）、脚本在线更新（`3136`） |
| `src/net.rs` / `src/data.rs` | DPAPI（`21-60`）、WinHTTP 翻译/更新/脚本请求、进程树内存（`379`）；数据模型与持久化（密码库 `251`、WebDAV `250`、无痕 profile `397`） |
| `src/pages.rs` | 各功能页 HTML：广告过滤（`425`）、下载中心（`405`）、密码库（`589`）、WebDAV 卡（`755`）、阅读模式（`991`）、功能清单（`974`） |
| `README.md` / `PROJECT_STATE.md` / `CHANGELOG.md` | 项目基线、机制清单、演进历史（源码级解读的语义索引） |

---

## 附录：median-browser 完整源码符号地图（囊括全部代码）

> 按文件列出 `src/` 6 个 `.rs` 的**全部**函数（`:行号` 名称），按职责簇分组，确保「所有代码」逐符号可定位。本篇正文已对「pywebview 不具备/有局限」的能力做了源码级展开；本附录补齐其余内部函数（UI 绘制、数据序列化、事件分发等）——它们不是借鉴重点，但逐符号列全，做到「所有代码」无遗漏。

### data.rs（16 函数）— 数据模型与持久化

- **serde 默认值**：`default`（`:145`/`:273`）、`default_sidebar_width`（`:171`）、`default_suspend_minutes`（`:175`）、`default_theme_color`（`:179`）、`default_translate_engine`（`:183`）、`default_translate_target`（`:187`）、`default_true`（`:223`）。
- **数据目录与迁移**：`now_secs`（`:318`）、`system_data_dir`（`:328`，`%LOCALAPPDATA%\MedianBrowser`）、`legacy_data_dirs`（`:337`）、`should_migrate`（`:351`）、`copy_dir_missing`（`:357`）、`data_dir`（`:394`）。
- **读写**：`load`（`:430`）、`save`（`:441`）。

### logic.rs（139 函数）— 纯逻辑（无 Windows 依赖，可 Linux 单测）

- **URL/搜索**：`search_url`（`:11`）、`url_encode`（`:20`）、`normalize_input`（`:36`）、`host_of`（`:60`）。
- **广告规则**：`AdRules::merge`（`:78`）/ `count`（`:84`）/ `blocks`（`:90`）/ `hide_selectors_for`（`:110`）、`parse_rules`（`:125`）、`match_pattern`（`:222`）、`glob_match`（`:263`）。
- **用户脚本**：`parse_userscript_header`（`:294`）、`html_unescape`（`:319`）、`parse_userscript_meta`（`:1943`）、`compare_script_versions`（`:2033`）、`userscript_has_code`（`:2059`）、`is_userscript_url`（`:1920`）。
- **编码/加密**：`b64_encode`（`:371`）/ `b64_decode`（`:382`）、`hex_encode`（`:405`）、`sha256`（`:410`）、`chacha_block`（`:463`）、`chacha20_xor`（`:492`）、`derive_key`（`:503`）、`encrypt_backup`（`:520`）、`decrypt_backup`（`:534`）。
- **书签 HTML/JSON 解析与导出**：`parse_bookmarks_html`（`:328`）、`parse_bookmarks_html_folders`（`:955`）、`folder_tree`（`:1032`）、`child_mut`（`:1023`）、`export_bookmarks_html`（`:1045`）+ `write_node`（`:1046`）、`export_bookmarks_json`（`:1069`）+ `write_node`（`:1070`）、`classify_bookmark`（`:1449`）。
- **备份 ZIP**：`crc32`（`:1098`）、`zip_store`（`:1110`）、`zip_read`（`:1162`）。
- **WebDAV/云备份**：`webdav_url`（`:559`）、`basic_auth_header`（`:572`）、`parse_cloud_backup_name`（`:582`）、`cloud_backup_label`（`:607`）、`parse_propfind_backups`（`:619`）、`xml_tag_text`（`:644`）、`xml_unescape`（`:659`）、`percent_decode`（`:667`）、`html_escape`（`:686`）。
- **窗口/标签决策**：`sidebar_width`（`:695`）、`split_ratio_clamp`（`:697`）、`new_window_same_tab`（`:702`）、`should_suspend`（`:711`）、`suspend_minutes_clamp`（`:732`）、`sidebar_width_clamp`（`:1441`）、`sidebar_is_icon`（`:1443`）。
- **更新清单**：`update_lines`（`:745`）、`parse_update_file`（`:764`）、`version_parts`（`:793`）、`version_newer`（`:809`）、`check_update_payload`（`:823`）。
- **OneTab**：`onetab_collect`（`:846`）、`onetab_remove_one`（`:866`）、`civil_from_days`（`:884`）、`civil_from_unix`（`:899`）、`onetab_group_label`（`:908`）。
- **文本/HTML 工具**：`json_escape`（`:922`）、`attr_value`（`:938`）、`text_width_est`（`:1697`）、`wrap_dialog_text`（`:1716`）、`file_url`（`:1789`）。
- **主题/颜色**：`parse_hex_color`（`:1210`）、`hex_color`（`:1218`）、`mix_white`（`:1224`）、`theme_palette`（`:1231`）、`darken`（`:1605`）、`incognito_palette`（`:1614`）、`blend`（`:1850`）、`caption_pill_colors`（`:1860`）。
- **翻译**：`translate_engine_order`（`:1240`）、`translate_target_code`（`:1249`）、`scrape_between`（`:1264`）、`parse_bing_params`（`:1274`）、`parse_bing_translation`（`:1295`）、`parse_edge_translations`（`:1306`）、`parse_google_translation`（`:1329`）、`json_unescape_until`（`:1367`）、`pack_segments`（`:1401`）、`split_packed`（`:1425`）。
- **历史/下载/剪贴板**：`history_day_label`（`:1478`）、`history_time_label`（`:1498`）、`history_matches`（`:1509`）、`download_segments`（`:1516`）、`parse_content_range`（`:1537`）、`clipboard_is_url`（`:1550`）、`paste_menu_label`（`:1586`）、`gesture_action`（`:1632`）、`bookmark_folders`（`:1673`）、`bookmark_folder_label`（`:1687`）。
- **标题栏文本**：`window_title`（`:1810`）、`caption_left_text`（`:1828`）、`caption_right_text`（`:1845`）、`caption_overlay_geometry`（`:1882`）、`is_our_prog_id`（`:1911`）。
- **单元测试**（`:2081-2660`，纯逻辑自证）：`input_normalization`、`rules_parse_and_block`、`match_patterns`、`userscript_header`、`bookmarks_html`、`bookmarks_folders_and_export`、`zip_backup_roundtrip`、`crypto_roundtrip`、`sidebar_split_and_same_tab`、`suspend_decision`、`update_parse_and_version`、`update_line_rotation`、`onetab_collect_and_remove`、`onetab_group_labels`、`webdav_join`、`cloud_backup_names`、`propfind_backup_list`、`theme_color_parse_and_palette`、`translate_engine_order_and_codes`、`bing_params_and_response_parse`、`edge_and_google_response_parse`、`pack_and_split_segments`、`civil_from_days_dates`、`classify_bookmark_four_groups`、`history_labels_and_matches`、`download_segments_plan`、`parse_content_range_header`、`sidebar_width_clamp_bounds`、`paste_menu_label_url_vs_search`、`dialog_wrap_and_file_url`、`gesture_recognition`、`incognito_palette_follows_theme`、`bookmark_bar_folders_and_prog_id`、`userscript_url_detection`、`userscript_meta_validation`、`caption_overlay_format_and_geometry`。

### main.rs（185 函数）— WebView2 环境 / 窗口 / 事件 / 动作分发

- **状态与工具**：`with_state`（`:198`）/ `with_state_mut`（`:202`）、`wide`（`:205`）、`pwstr_to_string`（`:209`）、`log`（`:217`）、`msg_box_system`（`:232`）/ `msg_box`（`:241`）、`fail`（`:250`）、`set_msg`（`:491`）、`rgb`（`:503`）、`js_str`（`:4486`）/ `js_idx`（`:4489`）/ `js_bool`（`:4505`）、`execute_in_active`（`:4505`）。
- **诊断与运行时**：`crash_dialog`（`:267`）、`unhandled_filter`（`:279`）、`install_diagnostics`（`:293`）、`runtime_present`（`:307`）、`download_bootstrapper`（`:316`）、`ensure_runtime`（`:331`）。
- **持久化/规则/密码库**：`save_store`（`:365`）/ `save_store_quiet`（`:392`）、`rebuild_rules`（`:398`）、`sub_rules_path`（`:414`）、`load_subscription_rules`（`:419`）、`vault_load`（`:436`）/ `vault_save`（`:448`）、`webdav_password`（`:461`）/ `set_webdav_password`（`:472`）、`random_bytes`（`:480`）。
- **主题与绘制**：`draw_official_icon`（`:512`）、`theme_primary`（`:547`）/ `theme_hover`（`:548`）/ `theme_press`（`:549`）/ `theme_strip`（`:550`）、`chrome_bg`（`:557`）/ `chrome_text`（`:564`）/ `chrome_icon`（`:567`）、`strip_bg`（`:570`）、`apply_theme`（`:577`）、`ss`/`tx`/`ty`/`trect`/`tpen`（`:621-632`）、`with_supersample`（`:632`）、`fill`（`:900`）、`circle_fill`（`:908`）、`polyline`（`:922`）、`draw_icon`（`:938`）、`ui_font`（`:1079`）、`draw_btn_text`（`:1090`）、`draw_item`（`:1106`）/ `draw_item_shapes`（`:1176`）。
- **窗口过程与控件**：`orig_proc`（`:670`）、`subclass`（`:676`）、`flat_btn_proc`（`:687`）、`edit_proc`（`:783`）、`site_btn_proc`（`:859`）、`tab_btn_proc`（`:900`）、`create_child`（`:1410`）、`layout`（`:1449`）、`wnd_proc`（`:7575`）、`main`（`:7892`）。
- **几何/布局/ chrome**：`sidebar_icon_mode`（`:1328`）、`sidebar_w`（`:1332`）、`split_geometry`（`:1342`）、`paint_chrome`（`:1353`）、`refresh_pane_headers`（`:1555`）、`update_window_title`（`:1589`）、`refresh_tab_buttons`（`:1607`）、`focused_tab_id`（`:1648`）、`sync_address_bar`（`:1657`）。
- **WebView2 环境/标签**：`active_webview`（`:1701`）、`tab_webview`（`:1709`）、`wait_callback`（`:1715`）、`create_environment`（`:1743`）、`gm_wrapper_script`（`:1789`）、`register_tab_events`（`:1867`）、`post_boxed`（`:2225`）、`create_tab`（`:2243`）/ `create_tab_ex`（`:2247`）、`activate_tab`（`:2437`）/ `activate_tab_by_id`（`:2466`）、`close_tab`（`:2473`）、`toggle_split`（`:2513`）、`open_in_other_side`（`:2544`）、`navigate_tab`（`:2574`）、`close_pane`（`:2595`）。
- **内部页/面板**：`navigate_internal`（`:2317`，内部页跳转）、`panel_title`（`:2324`）、`home_html`（`:2340`）、`panel_html`（`:2348`）、`refresh_active_panel`（`:2405`）、`open_panel`（`:2418`）。
- **网络回调**：`post_net_done`（`:3270`，把网络线程结果投递回 UI 线程）。
- **会话/导航/挂起**：`session_encode`（`:2621`）、`session_target`（`:2628`）、`save_last_tabs`（`:2645`）、`navigate_active`（`:2686`）、`resume_tab`（`:2696`）、`check_suspend`（`:2721`）、`collect_onetab`（`:2801`）、`close_tabs_batch`（`:2841`）、`onetab_restore_group`（`:2881`）/ `onetab_restore_one`（`:2917`）。
- **更新**：`start_update_check`（`:2956`）、`start_update_install`（`:2986`）、`apply_update`（`:3097`）、`cleanup_update_leftovers`（`:3141`）。
- **下载/离线**：`download_dir`（`:3164`）、`offline_files`（`:3188`）、`open_in_explorer_select`（`:3228`）、`unique_path`（`:3234`）、`dl_part_path`（`:3280`）/ `dl_meta_path`（`:3286`）/ `dl_read_meta`（`:3294`）/ `dl_write_meta`（`:3334`）、`start_multithread_download`（`:3334`）、`on_download_starting`（`:3567`）、`spawn_net`（`:3782`）。
- **WebDAV/云备份**：`webdav_cfg`（`:3803`）、`start_wd_upload`（`:3814`）、`auto_sync_ready`（`:3857`）、`check_auto_sync`（`:3871`）、`startup_auto_sync`（`:3885`）、`save_wd_fields`（`:3896`）、`wd_configured`（`:3912`）、`start_cloud_list`（`:3919`）/ `start_cloud_upload`（`:3946`）/ `start_cloud_delete`（`:3970`）/ `start_cloud_restore`（`:3991`）、`sync_payload`（`:4023`）/ `merge_sync_payload`（`:4044`）、`handle_net_done`（`:4089`）。
- **动作分发**：`handle_action`（`:4536`，GM/油猴/翻译/查找等 action 白名单鉴权）、`merge_payload_texts`（`:5618`）、`install_script_code`（`:4452`）、`clear_webview_cache`（`:4517`）。
- **书签导入导出/备份**：`parse_bookmarks_any`（`:5666`）+ `walk`（`:5671`）、`import_bookmarks_any`（`:5735`）、`export_bookmarks`（`:5767`）、`backup_file_name`（`:5795`）、`cloud_backup_name`（`:5803`）、`build_backup_zip`（`:5814`）、`export_backup`（`:5861`）、`import_backup`（`:5875`）/ `import_backup_bytes`（`:5900`）。
- **密码自动填充**：`pw_capture_script`（`:6065`）、`pw_entry_host`（`:6111`）、`pw_site_matches`（`:6122`）、`pw_touch_last_used`（`:6132`）、`pw_on_captured`（`:6148`）、`pw_on_login_detected`（`:6255`）、`pw_on_fill_request`（`:6364`）、`autofill`（`:6414`）。
- **翻译**：`bing_session`（`:6456`）、`form_encode`（`:6500`）、`bing_translate_one`（`:6504`）、`translate_with_engine`（`:6530`）、`translate_texts`（`:6603`）、`translate_settings`（`:6617`）、`translate_active_page`（`:6626`）、`translate_selection_text`（`:6657`）。
- **菜单/UI 交互**：`menu_height`（`:6694`）、`menu_item_y`（`:6700`）、`menu_item_at`（`:6710`）、`close_main_menu`（`:6717`）、`menu_wnd_proc`（`:6726`）、`show_main_menu`（`:6887`）、`menu_command`（`:6961`）、`set_zoom`（`:7039`）、`do_find`（`:7051`）、`toggle_bookmark`（`:7066`）、`navigate_from_edit`（`:7088`）、`handle_cmd`（`:7099`）。
- **提示气泡/tooltip**：`init_common_controls`（`:7191`）、`tip_wnd_proc`（`:7214`）、`create_tooltips`（`:7299`）、`tip_hide`（`:7358`）、`tip_text_for`（`:7372`）、`tip_text_width`（`:7380`）、`tip_tick`（`:7398`）、`update_collapse_tooltip`（`:7568`）。

### net.rs（20 函数）— WinHTTP / DPAPI / 文件对话框

`wide`（`:9`）、`load`（`:13`，动态加载 DLL 函数）、`dpapi`（`:37`）/ `dpapi_protect`（`:58`）/ `dpapi_unprotect`（`:62`）、`winhttp`（`:97`）、`http_request`（`:116`）、`http_download`（`:226`）、`process_tree_memory_bytes`（`:379`）、`local_tz_offset_minutes`（`:469`）、`file_dialog`（`:545`）/ `open_file_dialog`（`:597`）/ `save_file_dialog`（`:601`）/ `save_file_dialog_named`（`:604`）、`close`（`:632`）、`header`（`:646`）、`parse_url`（`:669`）、`open_request`（`:705`）、`http_probe_range`（`:782`）、`http_range_download`（`:802`，断点续传）。

### pages.rs（25 函数）— 内部页 HTML 生成

`set_theme`（`:16`）/ `set_private`（`:28`）、`private_css`（`:36`）/ `theme_css_vars`（`:52`）、`shell`（`:123`）、`engine_options`（`:139`）、`home`（`:146`）、`bookmarks`（`:189`）、`history`（`:284`）、`downloads`（`:351`）、`fmt_bytes`（`:412`）、`adblock`（`:424`）、`scripts`（`:504`）、`passwords`（`:589`）、`webdav_status_text`（`:617`）、`cloud_size_text`（`:637`）、`cloud_backup_section`（`:649`）、`theme_card`（`:694`）、`translate_card`（`:728`）、`perf_card`（`:743`）、`settings`（`:767`）、`onetab`（`:870`）、`about`（`:923`）、`reading`（`:983`）、`shortcuts`（`:1002`）。

### v13.rs（103 函数）— 自绘外壳 / 圆角弹窗 / 书签栏 / 手势 / 默认浏览器 / 脚本更新 / DWM

- **剪贴板/文本绘制**：`clipboard_text`（`:30`）/ `clipboard_set_text`（`:54`）、`edit_context_menu`（`:80`）、`rounded_rect_fill`（`:143`）、`draw_text`（`:164`）、`draw_prompt_icon`（`:188`）、`draw_sunglasses`（`:266`）。
- **圆角提示窗**：`modal_enter`（`:307`）/ `modal_exit`（`:315`）、`prompt_accent`（`:329`）、`prompt_size`（`:336`）、`prompt_max_scroll`（`:356`）、`prompt_scroll_by`（`:359`）、`prompt_btn_rects`（`:373`）、`prompt_close`（`:385`）、`prompt_wnd_proc`（`:394`）、`show_prompt`（`:577`）、`show_message_dialog`（`:592`）、`show_prompt_spec`（`:632`）、`show_input_prompt`（`:1093`）。
- **列表弹窗/输入框**：`popup_height`（`:760`）、`popup_item_y`（`:763`）、`close_list_popup`（`:766`）、`popup_wnd_proc`（`:775`）、`show_list_popup`（`:898`）、`input_btn_rects`（`:962`）、`input_close`（`:966`）、`input_wnd_proc`（`:987`）。
- **书签栏**：`add_or_move_bookmark`（`:1202`）、`remove_bookmark`（`:1233`）、`current_page`（`:1240`）、`anchor_below`（`:1250`）、`star_clicked`（`:1259`）、`site_info_clicked`（`:1318`）、`popup_action`（`:1387`）、`refresh_bookmark_bar`（`:1449`）、`bm_logo_width`（`:1457`）、`bm_compute`（`:1465`）、`bm_item_at`（`:1552`）、`bm_bar_wnd_proc`（`:1552`）、`create_bookmark_bar`（`:1740`）、`bm_menu_list_top`（`:1802`）、`bm_menu_height`（`:1806`）、`bm_menu_max_scroll`（`:1810`）、`bm_menu_close`（`:1819`）、`bm_menu_choose`（`:1830`）、`bm_menu_refilter`（`:1847`）、`bm_menu_scroll_by`（`:1863`）、`bm_menu_edit_proc`（`:1879`）、`bm_menu_wnd_proc`（`:1907`）、`track_menu`（`:2162`）、`run_menu_action`（`:2258`）、`folder_menu_actions`（`:2292`）、`bm_item_clicked`（`:2309`）、`bm_item_context`（`:2342`）。
- **拖拽收藏**：`drag_ghost_proc`（`:2376`）、`drag_ghost_show`（`:2403`）、`drag_ghost_hide`（`:2445`）、`drag_begin`（`:2452`）、`drag_move`（`:2465`）、`drag_end`（`:2498`）、`drag_cancel`（`:2513`）、`bm_bar_client_pt`（`:2523`）、`bm_set_drop_hover`（`:2538`）、`bm_clear_drop_hover`（`:2549`）、`bm_drop_bookmark`（`:2560`）。
- **窗口/手势/默认浏览器**：`open_new_window`（`:2580`）、`gesture_script`（`:2606`）、`handle_gesture`（`:2682`）、`reg_set_string`（`:2728`）/ `reg_get_string`（`:2750`）、`register_browser_candidate`（`:2793`）、`is_default_browser`（`:2823`）、`open_default_browser_settings`（`:2839`）、`maybe_prompt_default_browser`（`:2867`）。
- **用户脚本拦截/在线更新**：`userscript_should_intercept`（`:2907`）、`intercept_userscript`（`:2930`）、`on_userscript_fetched`（`:2945`）、`save_as_normal_download`（`:3042`）、`script_identity`（`:3109`）、`script_update_busy`（`:3116`）、`spawn_script_update_fetch`（`:3120`）、`script_check_update`（`:3135`）、`script_check_all_updates`（`:3167`）、`advance_script_update`（`:3203`）、`finish_script_update`（`:3264`）、`on_script_update_fetched`（`:3283`）。
- **DWM/自绘标题栏**：`dwm_procs`（`:3466`）、`dwm_composition`（`:3487`）、`dwm_caption_buttons`（`:3506`）、`dwm_extended_frame_bounds`（`:3536`）、`dwm_colorization`（`:3559`）、`reg_dword`（`:3575`）、`caption_colors`（`:3602`）、`caption_font`（`:3660`）、`caption_pill_width`（`:3678`）、`apply_caption_color`（`:3712`）、`create_caption_overlay`（`:3777`）、`sync_caption_overlay`（`:3824`）、`set_caption_page_title`（`:3916`）、`set_caption_active`（`:3926`）、`refresh_caption_overlay`（`:3935`）、`caption_wnd_proc`（`:3952`）。

> **覆盖率**：本附录 + 正文 §三~§十，覆盖了 `src/` 全部 6 个 `.rs` 的全部函数（data 16 + logic 139 + main 185 + net 20 + pages 25 + v13 103）。其中 `logic.rs` 的 `#[test]` 函数是纯逻辑自证（正文引用其断言），已归入「单元测试」簇。无遗漏符号。
