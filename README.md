<p align="center">
  <img src="./assets/nailong/animations-rigged/all-actions-preview.gif" width="720" alt="奶龙 Codex 桌宠九动作动态预览">
</p>

<h1 align="center">奶龙 Codex 桌宠</h1>

<p align="center">为 Codex Desktop 制作的原生 v2 动态桌宠资源包。</p>

<p align="center"><strong>当前版本：v0.5</strong></p>

## 功能

- 9 组原生状态动作，每组 8 帧或按 Codex 状态要求裁切。
- 真实走路、待机呼吸、捂肚爆笑、失败沮丧和托腮思考。
- 工作与检查状态使用穿西装、坐在电脑前敲代码的动作。
- Windows 可选安装爆笑音效；进入笑态后循环播放，离开后停止。
- 原生资源只需要 `pet.json` 和 `spritesheet.webp`，不修改 Codex 程序文件。

## 动作映射

| 行 | Codex 状态 | 奶龙动作 | 常见触发 |
| ---: | --- | --- | --- |
| 0 | `idle` | 待机呼吸与眨眼 | 无任务时 |
| 1 | `running-right` | 向右走路 | 拖动或移动 |
| 2 | `running-left` | 向左走路 | 拖动或移动 |
| 3 | `waving` | 捂肚爆笑 | 鼠标互动 |
| 4 | `jumping` | 捂肚爆笑 | 完成或互动成功 |
| 5 | `failed` | 沮丧垂下 | 任务失败 |
| 6 | `waiting` | 托腮思考 | 等待、推理、需要输入 |
| 7 | `running` | 西装敲代码 | 工作中 |
| 8 | `review` | 西装敲代码 | 检查中 |

静态预览位于 [`assets/nailong/previews-final`](./assets/nailong/previews-final)，完整动态图位于 [`assets/nailong/animations-rigged`](./assets/nailong/animations-rigged)。

## 安装

只想安装成品时，可下载仓库中的 [`nailong-codex-pet-v0.5.zip`](./output/nailong-codex-pet-v0.5.zip) 并解压。

### Windows

在项目根目录打开 PowerShell：

```powershell
$petDir = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex\pets\nailong'
New-Item -ItemType Directory -Path $petDir -Force | Out-Null
Copy-Item .\output\nailong\pet.json -Destination $petDir -Force
Copy-Item .\output\nailong\spritesheet.webp -Destination $petDir -Force
```

彻底退出并重新打开 Codex，然后在桌宠列表中选择 **奶龙**。

如需爆笑音效，再运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\output\nailong\install-laugh-sound.ps1
```

音效安装器会复制声音资源、启动监听器，并创建当前用户的开机启动快捷方式，不需要管理员权限。

### macOS / Linux

复制原生资源即可：

```bash
mkdir -p ~/.codex/pets/nailong
cp output/nailong/pet.json ~/.codex/pets/nailong/
cp output/nailong/spritesheet.webp ~/.codex/pets/nailong/
```

当前音效监听器使用 Windows 界面与屏幕识别能力，仅支持 Windows。

## 从源码生成

需要 Python 3.11+ 与 Pillow。首次使用先安装依赖：

```powershell
python -m pip install Pillow
```

重新生成并检查图集：

```powershell
python .\tools\prepare_nailong_rig_v4_assets.py
python .\tools\build_nailong_spritesheet.py
python .\tools\check_nailong_rig_continuity.py
```

生成结果：

- `output/nailong/spritesheet.webp`：完整 `1536 × 2288`、`8 × 11` 原生 v2 图集。
- `output/nailong/nailong-codex-upload.webp`：仅包含 9 个标准动作的上传版本。
- `assets/nailong/animations-rigged/all-actions-preview.gif`：九动作动态预览。

## 项目结构

```text
nailong-codex-pet/
├── assets/nailong/       # 参考图、动作帧、预览与构建素材
├── output/nailong/       # 可直接安装和发布的成品
├── tools/                # 图集构建、连续性检查和音效安装工具
├── ASSET-USAGE.md        # 素材使用边界
├── CHANGELOG.md          # 版本更新记录
├── NOTICE.md             # 非官方项目与第三方权利说明
└── README.md
```

## 已知限制

- Codex 原生播放器会在部分非待机状态播放若干轮后回到待机；这是当前客户端的播放行为，单纯替换资源包无法改变。
- 爆笑音效通过画面匹配判断动作，改变系统缩放、窗口透明效果或精灵图后，可能需要重新制作匹配帧。
- Codex 更新后如桌宠未刷新，请彻底退出客户端再重新打开。

## Demiurge 桌宠包

Demiurge 使用独立的声明式 `.demipet` 格式，不依赖 Codex 的固定状态播放器，也不需要通过画面匹配脚本触发音效。动作循环、单次播放、回退状态、事件绑定和音效均写入包内 `pet.json`。

先生成完整精灵图，再构建可在 Demiurge 设置页直接导入的桌宠包：

```powershell
python tools/build_nailong_spritesheet.py
python tools/build_demipet.py
```

成品位于 `output/nailong/nailong-demipet-v1.0.1.demipet`。Codex 原生包和 Demiurge 包可以从同一套素材独立构建，互不覆盖。

## 权利说明

这是非官方的个人桌宠项目，与“奶龙”相关权利方及 OpenAI 均无隶属、合作、赞助或背书关系。角色形象、名称及相关知识产权归各自权利人所有。公开分发或商业使用前，请自行确认拥有必要授权。详见 [NOTICE.md](./NOTICE.md)。
