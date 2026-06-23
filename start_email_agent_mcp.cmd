@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=%CD%
set EMAIL_AGENT_MCP_TRANSPORT=stdio
".venv\Scripts\python.exe" -m src.email_agent.mcp_server 2>> "mcp_claude_error.log"
