# socket-forward 终验补全（20270101-043025）

本轮在首次镜像（20270101-040913）与附件补全（v2）基础上做独立复核与追加归档；**未删除、覆盖或强制推送任何既有引用、Release 资产或提交**。

## 1. Release 资产独立重下比对

- 归档 Release：`archive-20270101-040913`（`https://github.com/Xihuan520/socket-forward/releases/tag/archive-20270101-040913`）
- 重新下载全部 **16 个资产**到全新目录并逐文件计算 SHA-256。
- 结果：**16/16 与本地规范副本字节一致**（`asset-compare.json`），无缺失、无大小不一致。

## 2. 附件穷尽复核

- 扫描源码树及元数据中的 **62 个 URL**：57 个为 GitHub API 采集自引用，4 个为仓库/作者/Wiki 链接，1 个为贡献者头像。
- Issue、PR、Release、Release 资产、评论、时间线事件均为 **0**；上游无 Tag、无 `refs/pull/*` 引用；Wiki 功能开启但从未初始化（`.wiki.git` 不存在），Pages/Discussions/Actions/Deployments/Milestones/Forks 均无内容。
- 上游源码树唯一二进制文件 `test/Datagram Test/image.jpg`（13,131 字节，Git blob `aeb92837a70014c921572cb1c7741aadbdf9956c`）已在首次附件补全中以原文件、保留目录结构 ZIP、清单和校验和归档。
- 本轮追加保存唯一被引用的外部图片：贡献者头像 `contributor-avatar.png`（460×460 PNG，108,730 字节，SHA-256 `544ed177f026faea1289bd961db41c10d289529985fdbad714b73d6beded8827`）。它不是 Issue/Release 附件，仅为贡献者元数据完整性而归档。
- 详细机器可读证据：`attachment-and-feature-audit.json`。

## 3. 功能位限制（如实记录）

- 经典 Projects REST 接口在当前环境返回 404（接口已不可用或无权限）。
- ProjectV2 的 GraphQL 查询需要 `read:project` OAuth scope；当前 token 仅授予 `delete_repo,gist,read:org,repo,workflow`，**无法枚举 ProjectV2 看板**。鉴于仓库无 Issue/PR/Release 且为单人 2022 年项目，存在看板的可能性低，但不能在未授权情况下断言为绝对为零。如需 100% 排除，需用具备 `read:project` 权限的 token 手动执行一次 GraphQL 检查。
- 上游无 LICENSE 文件，`license=null`，未自行补造许可证。

## 4. Git 引用与离线 Bundle

- 上游唯一引用：`main` → `dbaff8b7ba951c0d141951730848f4de0f8ec444`（与首次归档一致）。
- 目标 `main`、`mirror/archive` 包含镜像元数据提交；上游原始提交是目标 `main` 的祖先（非快进/强推均未发生）。
- 首次 Release 中的 Bundle 生成于最后两个元数据提交之前；本轮以**新文件名**重新生成包含全部分支、标签和最终镜像提交的全量 Bundle（见 Release 资产 `socket-forward-all-refs-20270101-043025.bundle`）。旧 Bundle 保留不删。
- 新元数据完整包：`socket-forward-mirror-complete-20270101-043025.tar.gz`；终验结论：`FINAL-AUDIT-20270101-043025.json`；校验清单：`SHA256SUMS-20270101-043025.txt`。

## 5. 复跑命令

```bash
git ls-remote https://github.com/Immortalqx/socket-forward.git
gh release download archive-20270101-040913 -R Xihuan520/socket-forward --dir verify-fresh
sha256sum -c SHA256SUMS-20270101-043025.txt
git bundle verify socket-forward-all-refs-20270101-043025.bundle
```
