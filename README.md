# Z_ROOT · 个人工作台

把不同领域的工作集中到一页。每个项目记录上次进度、下一步、成果和验证依据。开发工具、工程、笔记仍可保留在各自的位置。

## 第一次使用

准备 Python 3.10 或更高版本。在仓库根目录运行以下命令，无需安装其他包或启动服务器。

```sh
python init.py --open
```

首次交互运行时直接用 `python init.py` 可以选择领域。按回车只启用通用领域。也可用 `python init.py --yes` 无人值守初始化。在使用 python3 的系统上将命令中的 python 换成 python3。

工作台在 `Z_WORKSPACE/desk/index.html`，文字版在同目录的 `today.md`。第一次会看到虚构的 [社区声音地图](examples/field-notes/project.json)，新建自己的项目后示例自动隐藏。个人资料留在本机。

## 开始一个项目

```sh
python init.py --domain research --new field-study --title "街区观察"
python init.py --check
```

用编辑器打开 `Z_PROJECTS/records/field-study/project.json`。把 `resume` 改成上次的实际进度，把 `next` 改成一件可以继续做的事。在 `source` 填写已有的工程目录、文档或文件路径，留空会打开档案。状态可选进行中、待确认、已完成、已暂停。

将 [成果模板](templates/result.json) 里的对象填入 `results` 数组，替换成果路径和证据路径。两者都要能打开。可以参考 [示例项目](examples/field-notes/project.json) 和 [笔记模板](templates/note.md)。保存后执行 `python init.py --open` 刷新。重复运行不会重写项目档案。新项目会排在前面，可以调整本机配置里的 `projects` 顺序。

## 接入自己的工作区

通用领域始终启用。[可选领域](Z_MANAGER/core/domains.json) 包括软件工程、嵌入式、人工智能、机械设计、创意设计和科研写作。领域只提供分类，工具链由用户自行管理。

```sh
python init.py --domain software --domain embedded
python init.py --domain photo=摄影
```

已经有工作目录时，可将下面的相对路径换成实际位置。路径相对于 Z_ROOT 根目录，跨盘可用本机绝对路径。程序不会创建外部目录、复制工程或扫描整盘。

```sh
python init.py --workspace photo=../PHOTO_WORKSPACE
python init.py --link "资料导航=../NOTES/README.md"
```

本机配置保存在 `Z_MANAGER/local.json`。调整工作区或附加入口时重用相同名称即可。项目标识使用小写英文字母开头的短名称，可含数字和短横线。领域和项目不会因取消选择而删除。若路径失效，修改本机配置或档案后重新刷新。

## 和个人 Agent 协作

```sh
python init.py --brief field-study
```

命令只把指定项目的交接单打印到终端。核对其中的路径和内容后再决定分享范围。参照 [协作说明](templates/agent.md) 进行执行和复核。命令不会连接模型、外发信息、自动创建任务或获得新权限。

## 存放和备份

| 位置 | 用途 |
| --- | --- |
| Z_MANAGER | 通用程序、本机配置和管理工具 |
| Z_WORKSPACE | 可重新生成的页面和摘要 |
| Z_PROJECTS | 项目档案与本机成果 |
| Z_KNOWLEDGE、Z_MATERIALS、Z_RESOURCES | 知识、资料和资源 |
| Z_SKILL | 可选的技能入口，允许独立维护 |
| Z_MEMORY | 个人记忆，工作台不读取该目录内容 |

Git 只包含明确登记的发布文件。请另外备份本机配置、项目档案和原始成果。不要将隐私资料写进模板、示例、程序或这份说明。刷新会更新生成的页面，请编辑项目档案保存信息。浏览器可能直接显示 Markdown 和 JSON 源文。

## 测试与打包

```sh
python -m unittest discover -s tests
python tools/pack.py
```

打包工具只读取固定文件清单。生成的 `Z_MANAGER/releases/Z_ROOT-starter.zip` 内含一个 Z_ROOT 目录。它用于分发通用模板，无法恢复个人数据。
