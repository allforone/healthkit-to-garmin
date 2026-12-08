# healthkit-to-garmin

把 Apple Health 的历史训练记录高保真迁移到 Garmin Connect。

Apple 的「导出所有健康数据」会把训练心率聚合成粗粒度区间；一小时跑步可能只剩二十多个心率点。本项目通过 iPhone 上的侧载 App 直接调用 HealthKit 的 `HKQuantitySeriesSampleQuery`，拿到逐秒级数据，转换为 FIT 后上传 Garmin Connect。

> 本项目与 Apple、Garmin 无官方关联。上传使用 Garmin 非公开接口，可能随官方改动失效；如果不希望依赖非公开接口，可以跳过上传，手动在 Garmin Connect 网页导入 FIT 文件。

## 迁移流程

```text
iPhone HealthKit → 本地 HTTP JSON → hk2g fetch → HealthKit JSON
                 → hk2g convert → FIT 文件
                 → hk2g plan（与 Garmin 现有活动去重）
                 → hk2g upload → Garmin Connect
```

## 能保留的数据

- 开始/结束时间、时长
- GPS 轨迹、海拔
- 全分辨率心率序列
- 跑步功率、速度
- 步幅、垂直振幅、触地时间
- 距离、活动能量
- 训练名称与来源（元数据）

没有心率、也没有 GPS 的训练会被跳过，因为无法生成有效的 FIT 活动。

## 已知边界

- 导入到 Garmin Connect 的是 Connect 活动，不会回填手表本机活动列表，也通常不会通过 TrueUp 同步到手表。
- 拉取数据时 iPhone 必须保持 App 前台、屏幕解锁；锁屏后 iOS 会暂停 HealthKit 查询。
- iOS App 的本地 HTTP 服务没有鉴权，只在可信局域网使用，导完及时停止。
- Garmin 中国区账号需要 `hk2g login --cn`。
- 上传有幂等记录：失败的文件下次会重试，成功/重复的文件不会重复上传。

## 环境要求

- 有目标训练数据的 iPhone
- 装有 Xcode 的 Mac，且有可使用的 Apple 开发者账号
- Python 3.11+
- 推荐 [uv](https://docs.astral.sh/uv/)

## 安装

```bash
git clone https://github.com/allforone/healthkit-to-garmin.git
cd healthkit-to-garmin

uv sync --extra dev
# 或
python3 -m pip install -e '.[dev]'
```

## 1. 安装 iOS 导出 App

1. 用 Xcode 打开 `ios/HealthExport.xcodeproj`。
2. 选中 **HealthExport** target → **Signing & Capabilities**。
3. **Team** 选择你自己的开发者团队。
4. 把 **Bundle Identifier** 从 `com.example.HealthExport` 改成唯一值，例如 `com.<你的名字>.HealthExport`。使用别人占用过的标识符会报 *Failed Registering Bundle Identifier*。
5. USB 连接 iPhone，运行到真机。
6. iPhone 上进入 **设置 → 通用 → VPN 与设备管理**，信任开发者证书；iOS 16+ 若提示，打开 **开发者模式**。
7. 打开 App，点 **Start**，界面会显示 `http://<手机IP>:8080`。

如果显示 `127.0.0.1:8080`，重新编译安装：本项目已修复旧版硬编码 `en0` 的问题，会选取第一个非回环 IPv4 地址。

## 2. 拉取 HealthKit 数据

手机和 Mac 在同一个网络，App 保持前台、屏幕常亮。

```bash
export HEALTHEXPORT_HOST=<App显示的手机IP>
hk2g fetch
```

也可以显式指定参数：

```bash
hk2g fetch --host <手机IP> --port 8080 --out apple_health_export
```

默认导出所有来源。可按来源过滤：

```bash
hk2g fetch --source "Apple Watch"
hk2g fetch --exclude-source Keep --exclude-source Connect
```

输出目录：

```text
apple_health_export/
  workouts.json
  2026-01-04_running_12.json
  ...
```

## 3. 转换为 FIT

```bash
hk2g convert
# 只转换某类运动
hk2g convert --activity running
```

FIT 文件写入 `fit_files/<年>/<月>/`，文件名以 UTC 开始时间开头，例如 `2026-01-04_040923_Running.fit`。

## 4. 登录 Garmin Connect

```bash
hk2g login            # 国际区
hk2g login --cn       # Garmin 中国区 garmin.cn
```

账号密码交互式输入，MFA 会提示验证码。Token 缓存在 `~/.healthkit-garmin/garmin_tokens.json`，需要重新登录时加 `--force`。

## 5. 生成去重计划

```bash
hk2g inventory --from-year 2010 --out garmin_inventory.json
hk2g plan --window 120
```

`hk2g inventory` 拉取 Garmin 账号里已有的活动；`hk2g plan` 按 UTC 开始时间 ±120 秒匹配，把每个 FIT 标记为 `skip` 或 `upload`。窗口可用 `--window` 调整。

输出文件：`migration_plan.json`。

## 6. 上传

先预览：

```bash
hk2g upload --dry-run
```

确认无误后上传：

```bash
hk2g upload --pause 1.2
```

常用选项：

- `--limit N`：只上传前 N 个待传文件
- `--state uploaded.json`：幂等账本，失败文件保留待重试
- `--log upload_log.jsonl`：追加式结果日志

## 命令速查

```text
hk2g login      [--cn] [--email EMAIL] [--password PASSWORD] [--force]
hk2g fetch      [--host HOST] [--port PORT] [--out DIR] [--source S] [--exclude-source S] [--delay SEC]
hk2g convert    [--data DIR] [--out DIR] [--activity TYPE]
hk2g inventory  [--from-year YEAR] [--to-year YEAR] [--out FILE]
hk2g plan       [--data DIR] [--fits DIR] [--inventory FILE] [--out FILE] [--window SEC]
hk2g upload     [--plan FILE] [--state FILE] [--log FILE] [--dry-run] [--limit N] [--pause SEC]
```

## 开发

```bash
uv run pytest -v
```

测试使用合成数据，不需要手机、账号或网络。

## 致谢与许可

基于公开项目 [apple-health-export](https://github.com/brtkwr/apple-health-export)，并修复了来源过滤、iPhone IP 识别、Xcode 27 预览编译、Garmin 中国区、去重和上传幂等等问题。详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

MIT 许可，见 [LICENSE](LICENSE)。
