@echo off
rem instront-mcp - the MCP server (stdio; installed by instront-setup)
"%~dp0..\python\python.exe" -m instron_translator.mcp_server %*
