# backends — 专属路线模板（独立存在）

通用主模板 `templates/project-blueprints/web-desktop-source/src/main.py.tmpl`
（及其真源副本 `templates/shared/main.py`、兼容副本
`templates/web-desktop-source/src/main.py.tmpl`）只认下面这条 **MODE 约定**，
与任何具体框架无关；框架专属写法全部收在本目录，每个后端子目录独立存在、互不引用：

| 子目录 | MODE | `app` 形态 | 承载方式 | 依赖增量（{{BACKEND_DEPS}}） |
|---|---|---|---|---|
| `fasthtml/` | asgi | FastHTML `fast_app` 的 ASGI 对象 | uvicorn | `python-fasthtml>=0.6.0` |
| `fastapi/` | asgi | `FastAPI()` ASGI 对象 | uvicorn | `fastapi>=0.100` |
| `flask/` | wsgi | Flask `app`（WSGI 可调用） | wsgiref 线程服务 | `flask>=3.0` |
| `static/` | static | 导出 `WINDOW` 字典（无 app） | 无服务，本地文件 + js_api | 无 |

## 契约（通用 main.py 只依赖这两件事）

- `MODE`：`"asgi"` / `"wsgi"` / `"static"` 三选一。
- asgi / wsgi：模块导出 `app` 对象；static：模块导出 `WINDOW` 字典
  （键 `url` 优先、`html` 兜底、`js_api` 可选，与 `webview.create_window` 参数同名）。

## 选择方式

`scripts/bootstrap_project.ps1 -Backend <fasthtml|fastapi|flask|static>`
（缺省 `fasthtml`，与改造前行为一致）。bootstrap 按所选后端把本目录的
`app.py.tmpl`（static 另含 `static/index.html.tmpl`）拷进生成项目，
并把 `{{BACKEND_DEPS}}` / `{{BACKEND_LABEL}}` 注入 requirements 与 pyproject/readme。

## 新增后端

1. 新建 `<name>/app.py.tmpl`（导出 MODE 与对应形态）；
2. 在本表登记一行依赖增量；
3. bootstrap 的 `$BackendDeps` 表加一行。
通用主模板、launcher.py、质检脚本均无需改动。
