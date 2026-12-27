# 待办

- [ ] **手动核对 SSH 主机指纹并登录个人工作台**
  - 现状：本机 Python、HDC、OpenSSH 和 `config/group.key` 权限检查已通过，路径已保存到 `config/local.json`。DSH 非交互终端无法确认首次主机指纹，SSH 尚未实测通过。
  - 在普通 PowerShell 进入 `C:\Users\marcu\ohuav-student` 后运行：
    ```powershell
    python remote-helper/stage0.py --ssh-check
    ```
  - 首次连接时先向老师核对服务器出示的指纹：`[192.168.2.114]:22207`、`ssh-ed25519`、`SHA256:YbqjgE1c+gysuuNW5XiL9v0MWEtSnK5e1dmNlX3bjwg`。一致再输入 `yes`；不一致就停止并联系老师，不要删除 `known_hosts` 记录。
  - 通过标志：`SSH 已连接 · student07 · /home/student07/work`。
  - 远程连接信息：主机 `192.168.2.114`、端口 `22207`、用户名 `student07`、私钥文件 `config/group.key`、默认远程目录 `/home/student07/work`。
  - 后续：按 Stage 0.3 在 DSH 远程工作台保存该连接并核对 `whoami && pwd`。
