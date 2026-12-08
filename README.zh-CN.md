# healthkit-to-garmin

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%2B%20iOS-lightgrey.svg)](#环境要求)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#致谢与许可)

**Apple Health / Apple Watch 历史运动记录高保真导入 Garmin Connect（佳明）。**  
把苹果健康里的跑步、骑行、徒步、游泳等历史训练，连同逐秒心率、跑步功率、步幅、垂直振幅、触地时间和 GPS 轨迹，转换成标准 FIT 文件并批量导入佳明 Connect。也就是大家常搜的：**苹果健康导入佳明**、**Apple Watch 换佳明历史记录迁移**、**Apple Health to Garmin Connect**、**佳明导入历史运动数据**。

[English README](README.md) · [快速开始](#安装) · [常见问题](#常见问题-faq) · [为什么不能用苹果自带的导出](#为什么需要这个项目)

> 本项目与 Apple、Garmin 无官方关联。上传使用 Garmin 非公开接口，可能随官方改动失效；如果不希望依赖非公开接口，可以跳过上传，手动在 Garmin Connect 网页导入 FIT 文件。

## 目录

- [为什么需要这个项目](#为什么需要这个项目)
- [适合谁 / 常见搜索场景](#适合谁-常见搜索场景)
- [迁移流程](#迁移流程)
- [能保留的数据](#能保留的数据)
- [已知边界](#已知边界)
- [环境要求](#环境要求)
- [安装与快速开始](#安装)
- [命令速查](#命令速查)
- [常见问题 FAQ](#常见问题-faq)
- [相关搜索词](#相关搜索词)
- [开发](#开发)
- [致谢与许可](#致谢与许可)

## 为什么需要这个项目

Garmin 官方**不支持从 Apple Health / Apple Watch 反向同步历史运动数据**。而苹果自带的「导出所有健康数据」（`export.xml`）会把训练心率聚合成大约 15 分钟的粗粒度区间：一次一小时跑步可能只剩二三十个心率点，但同样的训练在 HealthKit 里其实保存着数百个逐秒采样点。

本项目通过侧载到 iPhone 的小 App 直接调用 `HKQuantitySeriesSampleQuery`，把全分辨率数据经由本地 HTTP 导出为 JSON，再转换为 Garmin Connect 能识别的标准 FIT 活动文件。因此你可以把多年 Apple Watch 训练历史一次性批量导入佳明账号，且不损失细节。

一句话概括：**HealthKit → JSON → FIT → Garmin Connect**。

## 适合谁 / 常见搜索场景

- 从 **Apple Watch 换到佳明手表**，想保留历史跑步、骑行记录（Apple Watch 换佳明，历史运动记录怎么迁移）。
- 想把 **苹果健康数据导入 Garmin Connect / 佳明**（苹果健康导入佳明、Apple Health 导入 Garmin）。
- 发现「导出所有健康数据」里的**心率点太少 / 心率数据不完整**，需要原始逐秒心率。
- 需要跑步功率、步幅、垂直振幅、触地时间等 **Running Dynamics**，而不只是距离和卡路里汇总。
- 历史训练里还有 **Keep、Garmin Connect 等第三方来源**，希望一起迁移，而不是只导出 Apple Watch 的记录。
- 希望**本地离线处理**：健康数据只从手机拉到自己的电脑，不经过第三方云服务。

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
- 侧载 iOS 导出 App 需要 Mac + Xcode；Python CLI 本身跨平台，拿到 JSON 后转换和上传可在任意 Python 3.11+ 环境运行。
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

### 1. 安装 iOS 导出 App

1. 用 Xcode 打开 `ios/HealthExport.xcodeproj`。
2. 选中 **HealthExport** target → **Signing & Capabilities**。
3. **Team** 选择你自己的开发者团队。
4. 把 **Bundle Identifier** 从 `com.example.HealthExport` 改成唯一值，例如 `com.<你的名字>.HealthExport`。使用别人占用过的标识符会报 *Failed Registering Bundle Identifier*。
5. USB 连接 iPhone，运行到真机。
6. iPhone 上进入 **设置 → 通用 → VPN 与设备管理**，信任开发者证书；iOS 16+ 若提示，打开 **开发者模式**。
7. 打开 App，点 **Start**，界面会显示 `http://<手机IP>:8080`。

如果显示 `127.0.0.1:8080`，重新编译安装：本项目已修复旧版硬编码 `en0` 的问题，会选取第一个非回环 IPv4 地址。

### 2. 拉取 HealthKit 数据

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

### 3. 转换为 FIT

```bash
hk2g convert
# 只转换某类运动
hk2g convert --activity running
```

FIT 文件写入 `fit_files/<年>/<月>/`，文件名以 UTC 开始时间开头，例如 `2026-01-04_040923_Running.fit`。

### 4. 登录 Garmin Connect

```bash
hk2g login            # 国际区
hk2g login --cn       # Garmin 中国区 garmin.cn
```

账号密码交互式输入，MFA 会提示验证码。Token 缓存在 `~/.healthkit-garmin/garmin_tokens.json`，需要重新登录时加 `--force`。

### 5. 生成去重计划

```bash
hk2g inventory --from-year 2010 --out garmin_inventory.json
hk2g plan --window 120
```

`hk2g inventory` 拉取 Garmin 账号里已有的活动；`hk2g plan` 按 UTC 开始时间 ±120 秒匹配，把每个 FIT 标记为 `skip` 或 `upload`。窗口可用 `--window` 调整。

输出文件：`migration_plan.json`。

### 6. 上传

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

也可以跳过上传命令，直接在 Garmin Connect 网页用 **+ → 导入数据** 手动导入生成的 FIT 文件。

## 命令速查

```text
hk2g login      [--cn] [--email EMAIL] [--password PASSWORD] [--force]
hk2g fetch      [--host HOST] [--port PORT] [--out DIR] [--source S] [--exclude-source S] [--delay SEC]
hk2g convert    [--data DIR] [--out DIR] [--activity TYPE]
hk2g inventory  [--from-year YEAR] [--to-year YEAR] [--out FILE]
hk2g plan       [--data DIR] [--fits DIR] [--inventory FILE] [--out FILE] [--window SEC]
hk2g upload     [--plan FILE] [--state FILE] [--log FILE] [--dry-run] [--limit N] [--pause SEC]
```

## 常见问题 FAQ

**苹果健康（Apple Health）里的运动记录能导入佳明吗？**  
可以。Garmin 官方没有 Apple Health 导入入口，但 Garmin Connect 支持导入标准 FIT 活动文件。本项目把 HealthKit 训练转换成 FIT 并批量上传，导入后会出现在 Garmin Connect 日历中。

**Apple Watch 换佳明后，历史跑步记录怎么迁移？**  
用本项目把历史训练导出为 FIT，再上传到 Garmin Connect。支持按开始时间自动去重，避免和账号里已有的活动重复。

**Garmin 官方支持从 Apple Watch 同步历史数据吗？**  
不支持。Apple 与 Garmin 之间没有反向迁移通道，FIT 文件是实际可行的交换格式。

**为什么苹果「导出所有健康数据」里的心率点这么少？**  
因为 `export.xml` 对训练心率做了约 15 分钟粒度的聚合。一次 65 分钟跑步可能只有二十多个心率点，而 HealthKit 里的逐秒序列有数百个点。本项目直接读 HealthKit，绕过这个限制。详见[为什么需要这个项目](#为什么需要这个项目)。

**导入后佳明手表上能看到这些活动吗？TrueUp 会同步吗？**  
不能。上传的活动只存在于 Garmin Connect 云端，不会回填手表本机活动历史，TrueUp 通常也不会补建这些活动。

**需要越狱 iPhone 或付费开发者账号吗？**  
不需要越狱。免费 Apple ID 配合 Xcode 自动签名（个人团队）即可把 App 装到自己的手机。

**Garmin 中国区（garmin.cn）账号能用吗？**  
可以，用 `hk2g login --cn`；国际区用 `hk2g login`。

**Keep、咕咚、Strava 等来源的训练也能迁移吗？**  
只要训练记录存在于 Apple Health 中就能导出，与来源无关。默认全部导出，也可用 `--source` / `--exclude-source` 筛选。

**Windows / Linux 能用吗？**  
Python CLI 跨平台，但侧载 iOS 导出 App 需要 Mac + Xcode。JSON 导出到磁盘后，转换和上传可在任意 Python 3.11+ 环境执行。

**健康数据会上传到第三方服务器吗？**  
不会。iPhone 只在局域网内把数据发给你的电脑，最终只有 FIT 文件上传到 Garmin Connect。

## 相关搜索词

也常被这些说法搜到：*Apple Health to Garmin*、*import Apple Watch workouts into Garmin Connect*、*transfer Apple Health data to Garmin*、*Apple Health export to FIT*、*Garmin Connect bulk import FIT*、*苹果健康导入佳明*、*Apple Watch 运动记录迁移到佳明*、*佳明导入历史活动*、*苹果健康心率数据不完整*、*Apple 健康导出 XML 心率聚合*、*Apple Watch 换 Garmin 历史数据*。

## 开发

```bash
uv run pytest -v
```

测试使用合成数据，不需要手机、账号或网络。

## 致谢与许可

基于公开项目 [apple-health-export](https://github.com/brtkwr/apple-health-export)，并修复了来源过滤、iPhone IP 识别、Xcode 27 预览编译、Garmin 中国区、去重和上传幂等等问题。详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

MIT 许可，见 [LICENSE](LICENSE)。
