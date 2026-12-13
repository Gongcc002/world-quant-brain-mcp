# Cursor 配置和 MCP 诊断

[English](#english)

先按 [主 README 的 Docker 步骤](../../README.md#一docker-安装推荐) 启动 MCP 服务，再用 Python 3.9 或更新版本，在仓库根目录运行以下命令。

```bash
python3 tools/wqbagent/wqbagent.py doctor
python3 tools/wqbagent/wqbagent.py cursor-config
```

把 `cursor-config` 输出的 `wqb-mcp` 条目合并到当前 Cursor 项目的 `.cursor/mcp.json`。如果 MCP 使用其他本机端口，两个命令都可传入 `--port`。

`doctor` 检查健康接口、MCP 握手和工具列表。要进一步验证 BRAIN 登录会话，运行 `python3 tools/wqbagent/wqbagent.py doctor --operators`。该命令调用 `get_operators` 并显示算子数量。新设备需要在本机的 `.env` 配置账号，并按 BRAIN 的要求完成登录。

诊断工具和本页说明采用 [MIT 许可证](LICENSE)。

## English

[中文](#cursor-配置和-mcp-诊断)

Start the MCP service using the [Docker instructions in the main README](../../README.md#一docker-安装推荐). With Python 3.9 or later, run these commands from the repository root.

```bash
python3 tools/wqbagent/wqbagent.py doctor
python3 tools/wqbagent/wqbagent.py cursor-config
```

Merge the generated `wqb-mcp` entry into `.cursor/mcp.json` in your current Cursor workspace. If your service uses a different local port, pass it to both commands with `--port`.

`doctor` checks the health endpoint, MCP handshake, and tool list. Run `python3 tools/wqbagent/wqbagent.py doctor --operators` to verify your BRAIN session. It calls `get_operators` and displays the number of operators returned. On a new device, configure your credentials in its local `.env` file and complete any sign-in steps requested by BRAIN.

The diagnostic tool and this guide are available under the [MIT license](LICENSE).
