# LangGraph Email Agent

一个用于学习和展示的 AI Email Agent 作品集项目。项目从本地命令行开始，逐步实现 Gmail API、Google OAuth、LangGraph、OpenAI Embedding、Chroma Vector DB、RAG、MCP Server，并可通过 Claude Desktop 这类 MCP 客户端调用。

> 这是学习型项目，不是生产级邮件系统。真实部署前需要进一步处理安全、权限、日志、错误恢复和用户数据保护。

## 项目目标

这个项目展示一条完整的 AI Agent 学习路线：

```text
计算机基础
↓
Python
↓
API / OAuth
↓
LangGraph
↓
RAG
↓
Vector DB
↓
MCP
↓
Agent
↓
Automation
↓
AI SaaS
```

最终效果：

```text
Claude Desktop / MCP 客户端
↓
调用 email-agent 工具
↓
LangGraph Email Agent
↓
Gmail API
↓
OpenAI Embedding + Chroma
↓
邮件查询、摘要、语义搜索
```

## 功能

- 使用 Gmail API 读取真实 Gmail 邮件
- 使用 Google OAuth Desktop App 授权，不保存 Gmail 密码
- 使用 LangGraph 编排 Agent 流程
- 支持规则版邮件分析，OpenAI LLM 分析可选
- 使用 OpenAI Embedding 将邮件写入 Chroma 向量数据库
- 支持 RAG 语义搜索历史邮件
- 暴露 MCP Server，可被 Claude Desktop 调用
- 提供本地 MCP stdio 测试脚本
- 支持代理配置，适合需要代理访问 Google API 的环境

## 项目结构

```text
.
├─ data/
│  └─ sample_emails.json          # 本地模拟邮件
├─ scripts/
│  └─ test_mcp_stdio.py           # 本地 MCP stdio 测试客户端
├─ src/email_agent/
│  ├─ cli.py                      # 命令行入口
│  ├─ email_sources.py            # Mock / Gmail 邮件来源
│  ├─ graph.py                    # LangGraph 工作流
│  ├─ mcp_server.py               # MCP Server 和工具定义
│  ├─ models.py                   # Email 数据结构
│  └─ vector_memory.py            # Chroma / RAG 记忆层
├─ .env.example                   # 环境变量模板
├─ .gitignore                     # Git 忽略规则
├─ requirements.txt               # Python 依赖
├─ start_email_agent_mcp.cmd      # Claude Desktop 启动 MCP 的包装脚本
└─ README.md
```

本地运行后还会出现：

```text
.env                # 本地真实配置，不提交
credentials.json    # Google OAuth 应用凭证，不提交
token.json          # Gmail 用户授权 token，不提交
.venv/              # Python 虚拟环境，不提交
.vector_db/         # Chroma 本地向量库，不提交
*.log               # 运行日志，不提交
```

## 技术栈

- Python
- LangGraph
- Gmail API
- Google OAuth
- OpenAI Embedding
- Chroma Vector DB
- MCP / FastMCP
- Claude Desktop MCP Client

## 安装

进入项目目录：

```powershell
cd "D:\Projects\Email Agent"
```

创建虚拟环境：

```powershell
python -m venv .venv
```

如果 PowerShell 禁止激活脚本：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

激活虚拟环境：

```powershell
.\.venv\Scripts\Activate.ps1
```

安装依赖：

```powershell
pip install -r requirements.txt
```

也可以不激活虚拟环境，直接使用：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --help
```

## 配置

复制配置模板：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```text
OPENAI_API_KEY=sk-your-real-key

GMAIL_CREDENTIALS_FILE=credentials.json
GMAIL_TOKEN_FILE=token.json

EMAIL_AGENT_USE_LLM=false
EMAIL_AGENT_USE_MEMORY=false
EMAIL_AGENT_MODEL=gpt-4.1-mini
EMAIL_AGENT_EMBEDDING_MODEL=text-embedding-3-small
EMAIL_AGENT_VECTOR_DIR=.vector_db

HTTP_PROXY=http://127.0.0.1:10808
HTTPS_PROXY=http://127.0.0.1:10808

EMAIL_AGENT_MCP_TRANSPORT=stdio
EMAIL_AGENT_MCP_HOST=127.0.0.1
EMAIL_AGENT_MCP_PORT=8000
EMAIL_AGENT_MCP_PATH=/mcp
```

如果不需要代理，可以删除或注释 `HTTP_PROXY` 和 `HTTPS_PROXY`。

## Gmail API 设置

1. 打开 Google Cloud Console
2. 创建项目
3. 启用 Gmail API
4. 配置 OAuth consent screen
5. 创建 OAuth Client，类型选择 Desktop App
6. 下载 JSON 文件并保存为项目根目录下的 `credentials.json`
7. 第一次运行 Gmail 功能时，会打开浏览器进行授权，并生成 `token.json`

`credentials.json` 表示应用身份，`token.json` 表示用户授权。二者都不要提交到 GitHub。

## 基础运行

运行模拟邮箱：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --source mock --query invoice
```

检查代理和 Google API 网络：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --network-check
```

读取 Gmail：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --source gmail --query "newer_than:7d" --limit 10
```

## LangGraph 工作流

核心流程在 `src/email_agent/graph.py`：

```text
fetch_emails
↓
retrieve_context
↓
analyze_emails
↓
format_report
```

每个节点接收 `AgentState`，返回需要更新的字段。LangGraph 负责按边的顺序执行节点。

## RAG / Vector DB

开启向量记忆：

```text
EMAIL_AGENT_USE_MEMORY=true
```

把 Gmail 邮件写入 Chroma：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --source gmail --query "newer_than:30d" --limit 50 --sync-memory
```

语义搜索历史邮件：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --memory-search "booking confirmation" --memory-k 5
```

先同步再搜索，避免漏掉新邮件：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --source gmail --query "newer_than:7d" --limit 50 --sync-before-search --memory-search "booking" --memory-k 5
```

检查 Chroma 状态：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --memory-status
```

## MCP / Claude Desktop

先用本地 MCP 测试脚本验证 server：

```powershell
.\.venv\Scripts\python.exe scripts\test_mcp_stdio.py --source mock --query invoice --limit 3
```

测试真实 Gmail：

```powershell
.\.venv\Scripts\python.exe scripts\test_mcp_stdio.py --source gmail --query "newer_than:7d" --limit 3
```

Claude Desktop 配置建议指向包装脚本：

```json
{
  "mcpServers": {
    "email-agent": {
      "command": "C:\\path\\to\\Email Agent\\start_email_agent_mcp.cmd"
    }
  }
}
```

Microsoft Store 版 Claude 的配置文件可能在：

```text
C:\Users\<你的用户名>\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json
```

普通桌面版通常在：

```text
C:\Users\<你的用户名>\AppData\Roaming\Claude\claude_desktop_config.json
```

Claude 可用工具：

```text
email_assistant              # 自然语言总入口
check_email                  # 快速邮件摘要
search_gmail                 # 精确 Gmail 查询和计数
sync_email_memory            # 同步邮件到 Chroma
search_email_memory          # 语义搜索向量记忆
sync_and_search_email_memory # 先同步再语义搜索
memory_status                # 检查 Chroma 状态
```

推荐在 Claude 中直接说：

```text
帮我查近 2 个月 GitHub 邮件有几封
```

或者：

```text
帮我找最近 7 天 booking 相关邮件并总结
```

`email_assistant` 会根据任务选择精确 Gmail 查询或 RAG 语义搜索。

## 安全说明

不要提交以下文件：

```text
.env
credentials.json
token.json
.vector_db/
.venv/
*.log
```

如果 API key 曾经泄露，应立即去对应平台撤销并重新生成。

## 常见问题

### PowerShell 无法激活虚拟环境

运行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

再运行：

```powershell
.\.venv\Scripts\Activate.ps1
```

### Gmail API 返回 SERVICE_DISABLED

说明当前 Google Cloud 项目没有启用 Gmail API。去 Google Cloud Console 启用 Gmail API 后重试。

### token.json 过期或 revoked

删除 `token.json` 后重新运行 Gmail 功能，浏览器会重新授权：

```powershell
Remove-Item token.json
```

### Claude 找不到 MCP 工具

确认 Claude 配置文件路径正确，并完全退出后重启 Claude Desktop。Microsoft Store 版 Claude 配置目录和普通版不同。

### Vector DB 权限或初始化失败

运行：

```powershell
.\.venv\Scripts\python.exe -m src.email_agent.cli --memory-status
```

确认 `Vector DB directory` 指向项目根目录下的 `.vector_db`。

## 作品集亮点

这个项目可以在作品集中展示：

- Google OAuth 和 Gmail API 集成
- LangGraph Agent 工作流设计
- OpenAI Embedding 与 Chroma 向量数据库
- RAG 语义搜索
- MCP Server 工具暴露
- Claude Desktop 本地工具调用
- 从本地脚本到 AI Agent 产品雏形的完整学习路线

## 后续计划

- 增加 SQLite 结构化邮件库
- 增加自动定时同步任务
- 增加更完整的错误处理和日志
- 增加 Web UI
- 设计 SaaS 多用户版本

