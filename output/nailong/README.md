# 奶龙 Codex 桌宠安装包

此目录包含可直接安装的奶龙 Codex 原生 v2 桌宠资源。

## 必需文件

```text
pet.json
spritesheet.webp
```

图集规格为 `1536 × 2288`，共 `8 × 11` 格，每格 `192 × 208`。

| 行 | Codex 状态 | 动作 |
| ---: | --- | --- |
| 0 | `idle` | 待机呼吸与眨眼 |
| 1 | `running-right` | 向右走路 |
| 2 | `running-left` | 向左走路 |
| 3 | `waving` | 捂肚爆笑 |
| 4 | `jumping` | 捂肚爆笑 |
| 5 | `failed` | 失败沮丧 |
| 6 | `waiting` | 托腮思考 |
| 7 | `running` | 西装敲代码 |
| 8 | `review` | 西装敲代码 |
| 9–10 | gaze | 16 向视线素材 |

## Windows 安装

在当前安装包目录打开 PowerShell：

```powershell
$petDir = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex\pets\nailong'
New-Item -ItemType Directory -Path $petDir -Force | Out-Null
Copy-Item .\pet.json -Destination $petDir -Force
Copy-Item .\spritesheet.webp -Destination $petDir -Force
```

彻底退出并重新打开 Codex，然后选择 **奶龙**。

可选安装爆笑音效：

```powershell
powershell -ExecutionPolicy Bypass -File .\install-laugh-sound.ps1
```

`animation-triggers.json` 是动作语义说明，不是 Codex 原生安装的必需文件。

动作预览、源码构建与权利说明见项目主页的 README。
