# socket-forward 本地隔离测试与合规审计报告（20270102-150151 CST）

- 上游：`Immortalqx/socket-forward`，测试基线提交 `dbaff8b7ba951c0d141951730848f4de0f8ec444`
- 目标仓库：`Xihuan520/socket-forward`
- 测试性质：**仅 loopback（127.0.0.1）+ 临时目录 + 临时高端口 + 独立进程组**的本地行为探测；未连接任何外部主机，未做端口扫描或未授权访问。
- 重要前提：上游仓库**没有单元测试、CTest、CI 配置或测试框架**（`*_test.go`/`*_test.cpp` 为 0，`.github/` 不存在）。因此以下是自动化脚本驱动的**集成探测与静态审计**，不是“测试套件通过率”；脚本退出码 0 只表示探测流程执行完毕，不代表缺陷不存在。

## 1. 环境与隔离方式

| 项目 | 结果 |
| --- | --- |
| 系统 | Ubuntu 22.04.5，内核 6.6.95；2 vCPU / 3.9 GiB；根分区可用约 9.7 GiB |
| 工具链 | GCC/G++ 11.4.0、CMake 3.22.1、Make、Python 3.12、`gh` 2.4.0；Go 1.23 存在但本项目是 C++，**无 `go.mod`**，故不适用 go vet/test |
| 容器/隔离 | `docker`/`podman`/`nerdctl` 均未安装；`unshare -n` 返回 `Operation not permitted`，当前进程无 `CAP_SYS_ADMIN`/有效 `CAP_NET_ADMIN`（bounding 中有但 effective 为 0），**无法创建独立 netns 或挂载 tmpfs** |
| 磁盘操作 | **未执行**分区、格式化、删除、强制挂载或物理设备操作；本次也未申请额外块设备。所有产物在普通目录，构建树可删除 |
| 网络隔离替代 | 全部服务通过 QA 补丁绑定 `SF_BIND_IP=127.0.0.1`（上游默认是 `0.0.0.0`），端口由操作系统临时分配；测试结束按进程组清理 |
| 依赖 | 系统提供 `libarmadillo`（头文件与 `.so` 均在）；源码中**没有任何 `arma::` 符号**，`CMakeLists.txt` 也未链接 armadillo，实际只依赖 pthread/libstdc++ 等系统库。OpenCV 头文件与 pkg-config 不存在，因此 `client-demo-2` 图像版和 `test/Datagram Test` 无法在当前环境构建（未尝试安装系统包，避免未经确认修改系统） |

完整只读环境清单：`env-audit.txt`。

## 2. 实际执行的构建命令与结果

```bash
cmake -S server -B build-server -DCMAKE_BUILD_TYPE=RelWithDebInfo
cmake --build build-server -j2
cmake -S client-demo-1 -B build-client -DCMAKE_BUILD_TYPE=RelWithDebInfo
cmake --build build-client -j2
```

- 上游原始 `CMakeLists.txt` 要求 `cmake_minimum_required(VERSION 3.23)`，本机为 3.22.1，**首次配置即失败**（记录于 `logs/02-build.txt`）。QA 副本仅将最低版本降到 3.16，未改业务逻辑。
- 服务端第一次编译因 QA 新增的 `inet_pton` 缺少 `<arpa/inet.h>` 而失败（**退出码 2**）；补上头文件后重新构建成功（**退出码 0**）。
- 客户端 `client-demo-1` 一次配置/构建成功（**退出码 0**），产物为未剥离的 PIE 可执行文件。
- 编译告警（`-Wall -Wextra`）主要是 `int` 与 `unsigned long` 符号比较，见 `logs/03-rebuild-and-warnings.txt`；无报错。
- 未生成覆盖率数据：上游无测试目标，且服务端没有优雅退出/信号处理，强制结束难以保证 gcov 落盘；**未伪造覆盖率百分比**。

QA 对构建/端口/绑定地址的全部改动仅存在于临时副本，统一 diff 见 `patch/qa-loopback-env-override.patch`：

1. CMake 最低版本 3.23→3.16（仅为适配当前 CMake）。
2. 服务端支持 `SF_BIND_IP`、`SF_PORT` 环境变量；**不设置时保持上游默认 `0.0.0.0:10000`**。
3. 客户端支持 `SF_HOST`、`SF_PORT`；默认仍是 `127.0.0.1:10000`。

**未把该补丁提交到上游镜像仓库**，因为它是本地测试适配；是否合入可由维护者决定。若需要，可作为后续普通提交（保留原作者与历史）。

## 3. 运行探测统计

脚本：`scripts/run_loopback_tests.py`、`scripts/run_raw_protocol.py`；原始输出：`logs/04-loopback-run.txt`、`logs/05-raw-protocol.txt`、`logs/06-one-frame-diag.txt`，逐连接日志在 `logs/scenarios/`。

自动化执行了 5 个独立行为场景和 1 个保守时序补充探测。**严格按“预期健壮行为”统计，没有可宣称通过的端到端消息转发断言**；具体如下：

| 场景 | 观察到的事实 | 判定 |
| --- | --- | --- |
| TCP 广播（原始 C++ 客户端，5 条短消息） | 两个客户端子进程均在首帧接收处抛出 `std::invalid_argument: stoi` 并终止；服务端随后出现 `rc=-13`（SIGPIPE）。日志：`broadcast-client*.log`、`broadcast-server.log`、`loopback-test-results.json` | **失败/不可靠**：自定义“ASCII 分片数 + 5ms 睡眠”协议缺少长度分隔与可靠边界，存在粘包/拆包、EOF 空串解析、向已关闭 socket 写入（SIGPIPE）等问题 |
| 客户端断连 | 服务端进程未整体崩溃，但对应工作线程的 `stoi` 异常被 `ThreadPool` 的 `std::packaged_task` 捕获；该连接的接收循环实际终止，`TcpSocket`/`SockInfo` 因 `delete` 被注释而未释放，`current_num` 也不会递减 | **连接级容错缺陷复现**：进程存活不等于连接被正确清理 |
| 畸形分片数后关闭 | 同上：非数字计数触发 `stoi`；线程池捕获异常，进程仍在，但该连接资源与计数未回收。另有并发写标准输出导致日志行交错（不影响结论） | **输入校验/资源回收缺陷复现** |
| 并发上限（10 个连接） | 第 11 个连接被接受后，日志出现“到达最大连接数量”；溢出分支执行 `sleep(10)`，期间不关闭新 socket、不处理该连接，并且 `current_num` 只增不减。见 `maxconn-server.log` 与 10 份客户端日志 | **容量控制缺陷复现**：超限连接处理会阻塞 accept 循环并泄漏已接受套接字 |
| 空闲/超时 | 空闲连接 3 秒后仍保持；源码未设置 `SO_RCVTIMEO` 或应用层心跳/超时 | **功能缺失（观察项）**：长连接占用名额，直到对端 TCP 关闭 |
| 保守时序原始 socket（计数后等 100ms 再发数据） | 单帧场景下服务端可完成监听、accept 与一次接收，进程未立即退出（`diag_one_frame.py`）；但双端广播脚本在首条数据发送时收到 `BrokenPipeError`，未取得完整的对端收包证据，因此**不把它计为广播成功**。该现象与上述竞态/写入失败一致，但精确触发条件依赖调度，已保留原始日志 | **证据不足，不做通过结论** |

补充事实：

- 上游 README 描述“数据转发/蜂窝网络多客户端通信”，代码实现的是**TCP 广播中继**（一条连接的消息向其他连接转发），不是代理节点、订阅分发、隧道封装或凭据收集。
- 名为 `test/Datagram Test` 的目录**没有实际 UDP socket 收发代码**（无 `sendto/recvfrom`），主要是内存中的分片/重组演示和 OpenCV 图像显示；因此“UDP 转发”在当前源码中**没有可执行的网络实现**，不能按 UDP 功能测试通过来报告。
- 未进行压测、长稳测试或真实蜂窝/跨网测试；这些需要授权的物理网络与设备，当前不具备条件。

## 4. 合规与安全审计（技术事实，非法律意见）

| 项目 | 结果 |
| --- | --- |
| LICENSE | 仓库无 `LICENSE`/`COPYING`；API 元数据 `license=null`。**未自行补造许可证**。默认版权规则下，他人使用/再分发的法律授权不明确，是否需要许可证及选用何种许可证应由原作者/法务确认。 |
| 依赖与漏洞 | 无 `go.mod`/`package.json`/`requirements.txt`/锁文件或容器镜像；C++ 仅使用 glibc、pthread、libstdc++ 等系统库，`armadillo` 为未实际引用的头文件依赖。**当前没有可用的 CVE 数据库/依赖扫描结果，不能声称无已知漏洞**；可在具备网络与工具时用系统包清单、`osv-scanner`/`trivy` 等复核。 |
| 密钥/令牌扫描 | 对 69 个被 Git 跟踪文件及完整 Git 历史做了 AWS Key、GitHub token、私钥、JWT、密码赋值、Slack token 的正则扫描：**0 命中**。这只是启发式检查，**不能替代专业密钥扫描或人工审计**；本机 `gh` 凭据未被导出、复制或写入报告。 |
| 敏感信息 | 未发现账号密码、Cookie、私钥或手机号等；硬编码内容仅为 `127.0.0.1`、端口 `10000`、中文运行提示和测试图片。`mirror/` 元数据中的作者公开主页/头像 URL 属于 GitHub 公开资料。 |
| 网络暴露面 | 服务端默认 `INADDR_ANY`（`0.0.0.0`）且无认证、无 TLS、无授权校验、无速率限制；在云主机上直接运行会对所有网卡暴露中继端口。QA 已改用 loopback，但**上游默认配置的暴露风险仍需在发布说明中提示**。 |
| 危险功能排查 | 未发现代理订阅、节点配置、翻墙/规避检测、凭据窃取、远程控制或未授权外联逻辑；唯一外联目标是代码中固定的 loopback 地址。该结论限于静态阅读和本次本地运行，不构成对二进制所有行为的保证。 |
| CI/测试发布 | 无 GitHub Actions、无 CTest 注册、无单元测试；Release 由镜像脚本生成。发布说明已记录“上游无 Release/Issue/PR/标签”，本轮新增 QA 报告与日志。 |
| 镜像与附件完整性 | 前序 28 个 Release 资产已全部重新下载并与本地 SHA-256 比对；本轮 QA 文件使用**新时间戳文件名**追加，不覆盖、不删除旧资产。完整元数据与原始附件均在 `socket-forward-mirror-complete-20270101-043025.tar.gz` 和 `socket-forward-full-delivery-20270101-043025.zip` 中。 |

## 5. 未完成项与人工授权边界

1. **物理磁盘分区/文件系统操作**：本轮未执行。若后续确需独立数据盘/分区，需要用户明确给出设备名（如 `/dev/vdb`）、分区方案、文件系统、挂载点并确认可修改；不会使用猜测的设备或执行格式化/删除。
2. **容器/独立网络命名空间**：当前账号无权限且无 Docker/Podman；如需真正的容器隔离，需要云厂商/管理员授权安装运行时或授予 `CAP_SYS_ADMIN`/用户命名空间。已用 loopback 临时端口和进程组作为替代。
3. **Windows 本机或 Android 真机辅助登录/验证**：本轮未切换到 Windows 执行环境，也未操作手机。若要做，需要用户明确授权具体动作（例如安装 ADB/驱动、USB 调试、扫码或登录），并由用户本人完成验证码/扫码/密码输入；**不会导出、复制或持久化密码、Cookie、Token、私钥或验证码**。
4. **OpenCV 图像版/真机 GUI**：需要安装 OpenCV 开发包或提供工具链；是否允许修改系统包清单需用户确认。`client-demo-2` 与 `Datagram Test` 还包含 GUI 窗口和 `waitKey`，无显示环境时需额外虚拟显示（Xvfb 已在本机运行，但仍需确认是否允许启动测试窗口）。
5. **上游健壮性修复**：本次只做测试与记录，未修改上游业务代码。若用户确认，可另起普通提交修复：长度前缀/分隔符、`recv<=0` 与 `stoi` 异常处理、`realloc` 长度 +1 与空指针检查、`SIGPIPE` 忽略、连接数与 `current_num` 生命周期、超时/心跳、默认 loopback 或显式绑定、可选认证/TLS。任何修复都保留原作者署名与历史，使用普通提交和快进推送；不强制推送、不 `prune`、不删除旧分支或 Release 资产。
6. **法律合规**：LICENSE 缺失、是否允许再分发/商用、依赖的 OpenCV/armadillo 许可兼容性，需要原作者或许可证/法务确认；本报告不提供法律结论，也不虚构许可证。
7. **ProjectV2 看板**：仍需带 `read:project` scope 的 token 才能完成 GraphQL 枚举；不影响本次代码测试。

## 6. 复跑入口

```bash
# 1) 在临时副本中应用 QA 兼容补丁（默认行为不变）
patch -p1 -d qa-src < patch/qa-loopback-env-override.patch
# 2) 构建
cmake -S qa-src/server -B build-server && cmake --build build-server -j2
cmake -S qa-src/client-demo-1 -B build-client && cmake --build build-client -j2
# 3) loopback 探测（端口自动选择，仅 127.0.0.1）
QA_OUT=$PWD QA_SERVER_BIN=$PWD/build-server/server \
QA_CLIENT_BIN=$PWD/build-client/client python3 scripts/run_loopback_tests.py
```

脚本中的“通过/失败”字段是对**预设理想行为**的自动判定；由于上游协议本身存在竞态，结果可能随调度变化，原始日志与 JSON 已保留，不应把偶发成功解释为协议已修复。
