import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

LOG_FILE = Path("fm.log")
IGNORED = (".DS_Store",)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    encoding="utf-8",
    format="%(asctime)s [%(levelname)s] %(message)s",
)

def main() -> None:
    logging.info("START fm")
    print("fm")

if __name__ == "__main__":
    main()