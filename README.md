# V1 提示词实验台

在固定模型、参数和种子的条件下比较提示词。简单版可试跑一张、跑批、看图和打分；进阶版支持词槽组合、TXT 文件夹、预检和分析。独立打分台可离线查看、筛选、评分并挑选优质样本。

## 安装和首次体验

1. 使用 Python 3.10 或更高版本及支持 IndexedDB、Web Locks 的现代浏览器，建议 Edge 或 Chrome。桌面系统将项目完整解压到可写目录；从 GitHub 获取时 `git clone` 后直接在该目录操作即可，本项目是独立工具，不需要放进 ComfyUI 的 custom_nodes。Windows 双击「安装.bat」，再双击「启动.bat」。其他系统运行 `python3 install.py --offline` 和 `python3 portable.py --open --offline`。核心程序使用 Python 标准库。
2. 默认实验台地址为 http://127.0.0.1:8190/prompt-lab.html，独立打分台为同端口的 /score.html。点击「载入示例实验」即可看两张演示原图，对未评样本打分或标为优选；关闭浏览器后仍可在同一浏览器配置中继续。示例球体为程序绘制的光照参考图。
3. 准备出图时，按 ComfyUI 官方安装流程在自己的环境安装 ComfyUI 和兼容的底模，启动后把地址填到 connection.json 的 comfy_url。使用同台机器默认的 8188 时可直接连接。运行 `python install.py` 检查节点和底模。使用远程后端时，底模和 LoRA 名称以该后端的模型列表为准。[ComfyUI 安装文档](https://docs.comfy.org/installation/system_requirements)
4. 在页面选自己的底模，导入 templates/基础实验.json，检查最终正、负面词，点「试跑 1 张」。确认效果后点「开始跑」。正式跑批逐张保存；查看其他实验或开始下一轮时保留原计划。通过历史记录「载入结果」选择中断的批次后，点「继续跑」。
5. workflows/studio.json 可在 ComfyUI 界面打开。选取已安装的 checkpoint；studio-api.json 提供同一图的 API 表示，其中 ckpt_name 是示例占位符，可替换为后端实际返回的文件名。

## 数据与配置

- 在同一浏览器和站点地址下，两页共享实验库。新增批次保留旧实验；刷新独立打分台可读最新进度。导入实验 ZIP 后可在没有原 ComfyUI 或原图片路径的环境看图并续评。试跑有独立记录。正式实验的统计仅使用人工评分，取消评分、0 分与人工 3 分各自保留。
- 「导出完整实验」包含版本化 manifest、原图、缩略图、评分、优选标记、实际提示词、种子及已记录参数。每张原图按 SHA-256 校验；缺图会列出文件名。ZIP 使用 STORE，按实验导出，需有容纳单个包的浏览器内存；单包上限为 ZIP32。当浏览器存储不足时请先备份。关闭无痕窗口或清浏览器站点数据可能清除本地实验。
- 「导出分析 JSON」供人工交流。把该文件和需要分析的选中图片交给 ChatGPT，说明挑选目标。可结合 results 中的 preferred、score、prompt、negative、combo 与 settings 整理下轮提示词，再用「导入配置」读入 V1 JSON。本流程由用户选择分享内容。
- 每组外部提示词可选择一个本地文件夹。每个 TXT 为一条提示词，支持质量、正面、负面和优胜组合；以 # 开头的说明行会忽略。配置导出包含外部素材快照，选择新的文件夹可以更换来源。主提示词保留中文注释、光标插入词槽和最终预览。
- 专项模板位于 templates/守岸人123_训练素材。每份使用独立 LoRA 和 WAI Illustrious SDXL v160；这三个专用模型和底模由使用者按其许可取得。基础模板和离线示例可独立使用。

## 外部运行环境

connection.json 中 port 为实验台本地端口，comfy_url 为后端地址。实验台默认仅监听本机回环地址。pickscore_path 是后端 PickScore 节点所需的模型路径，仅启用可选自动匹配度时使用；可在后端环境中配置。comfy_root 可指向本机的 ComfyUI 根目录，用于输出文件索引和目录统计。未配置时仍可通过后端 /view 取图。

启动器会读取项目内 TXT 和封面并生成索引。collect_downloads 控制是否在启动时收集配置下载目录中带分类前缀的 TXT；downloads_dir 可自定义。hardware_monitor 控制本机硬件采集；可选安装 `python -m pip install -r requirements-optional.txt`。GPU 指标需要本机可用的 nvidia-smi。手动重新建立已移动图片的索引可运行 `python build_img_index.py`。「应用模式打开.bat」以独立浏览器窗口启动。外部翻译按钮可能向翻译服务发送你选择翻译的文本。

## 升级、测试和发行

旧版 8188 的浏览器数据按来源隔离。先用**原浏览器、原地址**打开升级后的页面，在独立打分台导出要迁移的实验，再到 8190 导入。若从当前发行包升级旧静态部署，运行 `python migrate_static.py --static-dir "原 ComfyUI 前端 static 目录"`，脚本备份并安装迁移入口。各自保留旧站点数据直到核对完毕。之前被旧版截断或已删除的历史只能从已有备份恢复。

从评分整理下轮配置的示例见 [评分到配置](docs/评分到配置.md)。测试环境、修改记录与复验命令见 [验收记录](docs/验收.md)。发布目录的内容、素材来源和大文件安排见 docs/发行清单.md。自有代码以 GNU GPL v3.0 发布，见下方「许可证」。

维护交接与源码索引 / Maintenance history and source map: [双语任务日志](docs/任务日志.md)。

下一轮实验从这里开始：[下一步与续接](docs/下一步与续接.md)。

## 许可证

本项目自有代码以 [GNU General Public License v3.0](LICENSE) 发布，全文见根目录 LICENSE。`third_party/tag_presets/` 是上游 yawiii/comfyui_prompt_assistant 的 GPL-3.0 数据，来源、提交号与许可证见该目录的 NOTICE.md 和 LICENSE。`templates/` 中的守岸人配置只包含提示词、种子和模型注册名，不随包分发权重；ComfyUI、底模与 LoRA 由使用者按各自许可取得。
