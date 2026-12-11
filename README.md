# 程答 · 程序设计课程智能答疑与作业辅导平台

本科毕业设计《基于大语言模型的程序设计课程智能答疑与作业辅导平台的设计与实现》的本地项目。包含学生端、教师端、课程作业、判题与模型接口、演示课程数据、自动化测试和论文配套材料。

## Windows 启动

安装 Python 3.11 或 3.12，确保命令行可运行 `python --version`。双击 **start.cmd**。首次启动会在项目内创建虚拟环境并下载 Python 依赖，完成后在浏览器打开 **http://127.0.0.1:8000**。服务器只监听本机。关闭命令行窗口或按 Ctrl+C 即可停止服务。

目录包含已构建前端 `dist/`，正常启动无需 Node.js。修改前端后，在项目目录使用 Node.js 22.12+ 或 Node.js 24 执行 `npm ci` 和 `npm run build`。

也可在 PowerShell 手动启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```

## 演示路线

1. 点击“学生体验”，进入“统计正数个数”。题目初始代码故意漏掉最后一个元素。
2. 提交初始代码，查看第二个公开样例的预期输出与实际差异。点击“获取一级提示”，再查看下一层提示。
3. 将 `range(len(nums) - 1)` 改为 `range(len(nums))` 后重新提交。通过后可在提交记录中查看两个版本。
4. 在课程答疑页选“range(n) 为什么不包含 n？”，点击回答下方的引用打开讲义。
5. 退出登录，点击“教师体验”。可新增或修改讲义、维护题目与测试用例，并查看学生的提交。

演示用户为 `student` 与 `teacher`，口令均为 `demo1234`。数据写入项目内 `data/course.sqlite3`，重新启动保留提交与课程资料。

## 布置课程作业

教师进入「课程作业」，从题库选择题目、设置截止时间并发布。发布时会保存题目、样例、判题用例和提示的当前版本。教师可以延长截止时间，并按学生查看已提交、已通过的题数及提交次数。

学生从「课程作业」进入题目，提交后可获取分层提示并修改重交。作业结束后仍可回看历史提交。作业进度按每题是否曾通过计算。「编程练习」中的自由练习记录单独保存，不计入正式作业。启动时会创建作业相关的新表，已有题库和提交记录可继续使用。

## 接入真实服务

将 `.env.example` 复制为 `.env` 并重启服务。环境变量优先于 `.env`。密钥仅放在后端配置。

| 配置 | 用途 |
|---|---|
| `LLM_ENV_FILE` | 可选的本机模型配置文件路径。服务端仅使用其中的 `LLM_BASE_URL`、`LLM_MODEL` 和 `LLM_API_KEY`。 |
| `LLM_BASE_URL` | 服务商 Chat Completions 接口根地址，包含必要的路径前缀。后端会追加 `/chat/completions`。 |
| `LLM_MODEL` | 服务商要求的模型标识。 |
| `LLM_API_KEY` | 服务商密钥。 |
| `JUDGE0_BASE_URL` | 学校或自管 Judge0 CE 地址，建议使用授权的受控实例。 |
| `JUDGE0_LANGUAGE_ID` | 实例上的 Python 3 语言 ID，接入前按该实例语言列表核对。 |
| `JUDGE0_TOKEN` | 实例配置的 X-Auth-Token，实例无需鉴权时留空。 |
| `DEMO_ACCOUNTS` | 默认 1。课堂试用前设为 0，并用账号创建命令建立各自账号。 |

未设置模型时，课程答疑返回带出处的讲义原文，作业辅导使用题目预设提示及公开评测反馈。模型请求失败时，页面标记本地回退来源。启用模型后，外部服务会收到生成提示所需的学生代码及公开评测信息，课堂使用应先确定授权和数据处理方式。

指定 `LLM_ENV_FILE` 时，当前进程或项目 `.env` 中明确设置的同名模型参数优先。更改项目 `.env` 后重启服务。模型提供商密钥只由后端读取。

未设置判题地址时，项目使用受限的 Python 语法子集解释器，适合内置的四道基础题。解释器支持整数、字符串、简单列表、变量、分支、循环、常用输入输出与下标。函数定义、导入、自定义方法和部分 Python 语法需要完整评测服务。使用 Judge0 模式时，业务服务提交评测任务并获取结果。隐藏样例执行在配置的判题服务上，浏览器和模型接口只收到公开诊断信息。

```powershell
.\.venv\Scripts\python.exe -m server.create_user learner1 学生一 student
.\.venv\Scripts\python.exe -m server.create_user instructor1 任课教师 teacher
```

本项目以本机答辩和功能原型为部署范围。校内上线需要针对运行环境补齐账号管理、HTTPS、流量限制及独立评测服务的维护策略。

## 测试和实验

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m server.experiment prepare
```

`prepare` 会执行并验证 40 份人工构造的错误提交，生成 `data/experiment/samples.json`。配置真实模型后，可显式运行 `.\.venv\Scripts\python.exe -m server.experiment run`。该命令会发出 80 次模型请求并生成评分表、分组映射和请求失败记录。评分与结果分析流程见 `docs/实验方案.md`。

本地 API 文档位于 `http://127.0.0.1:8000/docs`。

## 目录

| 位置 | 内容 |
|---|---|
| `web/` | Vue 页面、样式和入口 |
| `server/` | FastAPI 接口、SQLite 数据模型、评测、检索与模型适配 |
| `dist/` | 供后端直接提供的构建前端 |
| `tests/` | 接口、权限、评测与模型适配测试 |
| `docs/` | 任务书、开题报告、论文初稿及实验方案 |
