#!/usr/bin/env python3
"""Back up all partitions of a Toshiba AC100 via nvflash and generate restore files."""
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path


TYPES = {"BCT": "boot_config_table", "PT": "partition_table"}
# FIXME: EBT cant be used in partition table while using raw BCT (already have attached bootloader)
#TYPES["EBT"] = "bootloader"
NO_FILE = {"BCT", "PT"}
LAST_SIZE = "0xFFFFFFFFFFFFFFFF"

DEPS_DIR = Path(__file__).resolve().parent / "deps"
BKP_ROOT = None

log = logging.getLogger("ac100-bkp")


def run(cmd, **kw):
    log.debug("run: %s", " ".join(map(str, cmd)))
    try:
        return subprocess.run(cmd, check=True, **kw)
    finally:
        print()


def parse_table(path):
    parts, cur = [], None
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k == "PartitionId":
            cur = {}
            parts.append(cur)
        if cur is not None:
            cur[k] = v
    return parts


def main():
    fmt = "%(asctime)s %(levelname).1s %(message)s"
    if sys.stderr.isatty():
        fmt = f"\033[1m{fmt}\033[0m"
    logging.basicConfig(level=logging.INFO, format=fmt)

    log.info(" > Preparing backup directory")
    global BKP_ROOT
    bkp_root = BKP_ROOT = Path("backup-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    bkp_raw = bkp_root / "raw"
    bkp_raw.mkdir(parents=True)
    pt_txt_path = bkp_root / "raw" / "partition_table.txt"
    bkp_deps = bkp_root / "deps"
    bkp_deps.mkdir()
    deps_files = ("nvflash", "fastboot.bin", "mkbootimg", "tegrarcm", "bct_dump", "cbootimage")
    run(["cp", "-p", *(DEPS_DIR / pf for pf in deps_files), bkp_deps])
    nvflash = bkp_deps / "nvflash"
    bct_dump = bkp_deps / "bct_dump"

    log.info(" > Reading BCT and PT partitions")
    run([
        nvflash, "--bl", bkp_deps / "fastboot.bin",
        "--getbct", "--bct", bkp_raw / "02-BCT.bin",
        "--getpartitiontable", pt_txt_path
    ])

    parts = parse_table(pt_txt_path)
    if not parts:
        log.error("no partitions found in %s", pt_txt_path)
        sys.exit(1)

    # TODO?: RAM Overclock cbootimage -t20 -gbct bct.cfg bct_new.bin
    with (bkp_root / "bct.cfg").open("w") as f:
        run([bct_dump, bkp_raw / "02-BCT.bin"], stdout=f)

    log.info(" - Configure BCT and PT")

    # restore.sh is left open on purpose: the process always exits right after, flush keeps it current
    script = bkp_root / "restore.sh"
    restore_script_fd = script.open("w")
    script.chmod(0o755)

    cfg = ["[device]", "type=sdmmc", "instance=3", ""]
    print(
        "#!/bin/bash",
        "set -e",
        "cd \"$(dirname \"$0\")\"",
        "",
        "deps/nvflash --bl deps/fastboot.bin --setbct --bct raw/02-BCT.bin --configfile partition_table.cfg --create",
        sep="\n", file=restore_script_fd, flush=True)

    for i, p in enumerate(parts):
        pid = int(p["PartitionId"])
        name = p["Name"]
        last = i == len(parts) - 1
        size = LAST_SIZE if last else int(p["NumSectors"]) * int(p["BytesPerSector"])
        cfg += [
            "[partition]",
            f"name={name}",
            f"id={pid}",
            f"type={TYPES.get(name, 'data')}",
            "allocation_policy=sequential",
            "filesystem_type=basic",
            f"size={size}",
            "file_system_attribute=0",
            "partition_attribute=0",
            "allocation_attribute=8",
            "percent_reserved=0",
            *([] if name in NO_FILE else [f"#filename=raw/{pid:02d}-{name}.bin"]),
            "",
        ]
    (bkp_root / "partition_table.cfg").write_text("\n".join(cfg))

    for p in parts:
        pid, name = int(p["PartitionId"]), p["Name"]
        if name in NO_FILE:
            continue
        fname = f"{pid:02d}-{name}.bin"
        log.info(f" > Reading '{name}' partition")
        run([nvflash, "--resume", "--read", str(pid), bkp_raw / fname])
        print(f"deps/nvflash --resume --download {pid} raw/{fname}", file=restore_script_fd, flush=True)

    log.info(" > Backup done: %s", bkp_root)


if __name__ == "__main__":
    code = 0
    try:
        main()
    except subprocess.CalledProcessError as e:
        log.error("command FAILED (exit %d): %s", e.returncode, " ".join(map(str, e.cmd)))
        code = e.returncode
    except OSError as e:
        log.error("%s", e)
        code = 1
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    except KeyboardInterrupt:
        log.error("interrupted")
        code = 130

    if code and BKP_ROOT and BKP_ROOT.exists():
        broken = BKP_ROOT.with_name(BKP_ROOT.name + "-broken")
        BKP_ROOT.rename(broken)
        log.error("backup is INCOMPLETE, renamed to %s", broken)
    sys.exit(code)
