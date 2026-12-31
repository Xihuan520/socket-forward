# Immortalqx/socket-forward 完整离线镜像 20270101-040913

- 上游：https://github.com/Immortalqx/socket-forward
- 镜像：https://github.com/Xihuan520/socket-forward
- 分支：`main`
- 镜像提交：`dbaff8b7ba951c0d141951730848f4de0f8ec444`
- Issue/PR：0（Issue 0 / PR 0）
- Release/资产：0/0
- 附件候选/成功/失败：0/0/0
- 元数据错误：0；详见 `collection-errors.json`。

## 资产

- `*-all-refs-*.bundle`：全部 Git 引用（含 PR 原始引用，若有）。
- `*-source-*.tar.gz`：指定上游提交的源码快照。
- `*-mirror-metadata-*.tar.gz`：Issue/PR/评论/附件/Wiki/仓库元数据。
- `SHA256SUMS.txt`：本 Release 初始文件校验和。
- `VERIFY.json`：上传后下载比对、Git 引用和 bundle 校验结果。

## 校验

```bash
sha256sum -c SHA256SUMS.txt
git bundle verify *.bundle
```

上游未提供的 Release、Issue、PR、附件或 Wiki 页面不会被伪造；不可达项保留错误记录。

---

## 后续新增：仓库内二进制附件独立归档

本次在首次归档后追加了上游源码树中唯一被 Git 跟踪的二进制文件 `test/Datagram Test/image.jpg`，并新增独立压缩包、原文件、附件清单、说明和校验文件：

- `socket-forward-datagram-test-20270101-040913.jpg`
- `socket-forward-tracked-attachments-20270101-040913.zip`
- `socket-forward-attachment-manifest-20270101-040913.json`
- `socket-forward-attachment-addendum-20270101-040913.md`
- `socket-forward-attachment-checksums-20270101-040913.txt`

原始 Release 资产全部保留；该附件本来也已包含在源码包、Git Bundle 和完整提交历史中。
