"""Offline entry point for the portable Z_ROOT workspace."""

import argparse
import sys
import webbrowser
from pathlib import Path

from Z_MANAGER.core.desk import Desk, read_json


def select_domains(catalog):
    options = list(catalog)[1:]
    print("已启用通用工作区。按需添加领域，直接回车可跳过。")
    for i, key in enumerate(options, 1):
        print(f"  {i}. {catalog[key]} ({key})")
    raw = input("输入编号或自定义标识=名称，多项用逗号分隔 > ")
    choices = []
    for item in raw.replace("，", ",").split(","):
        item = item.strip()
        if item.isdecimal() and 1 <= int(item) <= len(options):
            choices.append(options[int(item) - 1])
        elif item:
            choices.append(item)
    return choices


def main():
    parser = argparse.ArgumentParser(description="创建、刷新和核对本机工作台")
    parser.add_argument("--yes", action="store_true", help="首次使用时跳过选择")
    parser.add_argument(
        "--domain", action="append", default=[], help="领域标识或 id=名称，可重复"
    )
    parser.add_argument(
        "--workspace", action="append", default=[], help="领域标识=已有目录或入口文件"
    )
    parser.add_argument(
        "--link", action="append", default=[], help="附加导航，名称=文件路径"
    )
    parser.add_argument("--new", metavar="ID", help="创建独立项目档案")
    parser.add_argument("--title", help="项目名称")
    parser.add_argument("--source", help="已有工程或项目说明的路径")
    parser.add_argument("--open", action="store_true", help="刷新后在浏览器打开")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="只读校验登记路径和页面")
    group.add_argument("--brief", metavar="ID", help="只输出指定项目的本地交接单")
    args = parser.parse_args()
    if (args.check or args.brief is not None) and (
        args.domain or args.workspace or args.link or args.new is not None or args.open
    ):
        parser.error("检查和交接命令不能同时修改工作台")
    if args.new is None and (args.title is not None or args.source is not None):
        parser.error("--title 和 --source 须与 --new 同用")
    if args.new is not None and len(args.domain) > 1:
        parser.error("创建项目时请指定一个领域")
    root = Path(__file__).resolve().parent
    try:
        desk = Desk(root)
        if args.check:
            desk.check()
            return
        if args.brief is not None:
            print(desk.brief(args.brief))
            return
        if (
            not desk.config_file.exists()
            and not any(vars(args).values())
            and sys.stdin.isatty()
        ):
            args.domain = select_domains(
                read_json(root / "Z_MANAGER/core/domains.json")
            )
        desk.refresh(args)
        print("工作台", desk.page)
        print("本机配置", desk.config_file)
        if args.open:
            webbrowser.open(desk.page.as_uri())
    except (ValueError, OSError, EOFError, KeyError, TypeError) as error:
        parser.exit(1, f"未完成，{error}\n")


if __name__ == "__main__":
    main()
