"""实验 1：Python 开发环境验证程序（Hello World）"""

import platform
import sys


def main() -> None:
    print("Hello, World! Welcome to Resume Workbench (Backend - Python).")
    print(f"Python Version : {sys.version.split()[0]}")
    print(f"Platform       : {platform.system()} {platform.release()}")


if __name__ == "__main__":
    main()
