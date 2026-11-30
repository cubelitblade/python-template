# Python 项目模板

## 使用模板

从模板创建并克隆新仓库后，在新仓库中执行一次初始化：

```sh
uv run --no-project scripts/init_project.py my-project
```

脚本会将项目名和 CLI 名设为 `my-project`，包名设为 `my_project`，同步更新覆盖率配置、示例测试和锁文件。
随后按 `.python-version` 重建 `.venv` 并同步开发依赖。脚本使用独立环境运行；直接从待重建的 `.venv` 执行会被拒绝。
已有虚拟环境会先备份，锁定或同步依赖失败时恢复修改的文件和原环境；初始化成功后删除旧环境备份。
若 `.venv` 是符号链接或不含 `pyvenv.cfg`，脚本会拒绝替换。重复初始化或目标包目录已存在时也会停止。
