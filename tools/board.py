"""Opt-in provisioning for unprotected Stamp-S3A N8 boards. Requires esptool 5.1."""

import argparse
import hashlib
import json
import os
import secrets
import struct
from datetime import datetime
from pathlib import Path

import esptool
from serial.tools.list_ports import comports

ROOT = Path(__file__).resolve().parents[1]
SIZE = 0x800000
BASE = Path.home() / ".tickerlight-backups"


def guard(ok, reason):
    if not ok:
        raise SystemExit(reason)


def identify(rom, serial):
    guard(
        rom.CHIP_NAME == "ESP32-S3" and not rom.secure_download_mode,
        "Expected ESP32-S3 in normal download mode",
    )
    info = rom.get_security_info()
    guard(
        info["chip_id"] == 9
        and info["flags"] == 0
        and info["flash_crypt_cnt"] == 0
        and not rom.get_secure_boot_enabled()
        and not rom.get_flash_encryption_enabled(),
        "Protected or unexpected chip state. Stop.",
    )
    guard(bytes(rom.read_mac()).hex(":") == serial, "USB serial and MAC differ")
    esptool.attach_flash(rom)
    guard(
        rom.flash_id() == 0x174020 and rom.read_status(2) == 0x0200,
        "Only the tested 8 MiB XMC variant with status 0200 is supported",
    )


def save(folder, name, data):
    path = folder / name
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    path.chmod(0o400)


def backup(rom, serial):
    BASE.mkdir(mode=0o700, exist_ok=True)
    guard(
        not BASE.resolve().is_relative_to(ROOT),
        "Backups must stay outside the repository",
    )
    folder = BASE / (datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4))
    folder.mkdir(mode=0o700)
    print("Private backup folder", folder, flush=True)
    stub = rom.run_stub()
    esptool.attach_flash(stub)
    for name in ("original.bin", "readback.bin"):
        data = esptool.read_flash(stub, 0, SIZE, no_progress=True)
        guard(len(data) == SIZE, "Incomplete read")
        save(folder, name, data)
    guard(
        (folder / "original.bin").read_bytes()
        == (folder / "readback.bin").read_bytes()
        == data,
        "Readbacks differ. Do not flash.",
    )
    esptool.verify_flash(stub, [(0, data)])
    digest = hashlib.sha256(data).hexdigest()
    save(
        folder,
        "verified.json",
        json.dumps({"serial": serial, "sha256": digest}).encode(),
    )
    folder.chmod(0o500)
    print("SHA-256", digest, "\nVerified. Board left in download mode.")


def load_backup(folder, serial):
    guard(
        folder and folder.resolve().parent == BASE.resolve(),
        "Specify the private backup folder",
    )
    meta = json.loads((folder / "verified.json").read_bytes())
    data = (folder / "original.bin").read_bytes()
    guard(
        meta["serial"] == serial
        and len(data) == SIZE
        and data == (folder / "readback.bin").read_bytes()
        and hashlib.sha256(data).hexdigest() == meta["sha256"],
        "Backup invalid or belongs to another device",
    )
    return data


def release(target="stamp-s3a"):
    guard(target in ("cardputer-adv", "stamp-s3a"), "Unknown target")
    build = ROOT / "firmware/.pio/build" / target
    images = []
    for addr, name, limit in [
        (0, "bootloader", 0x8000),
        (0x8000, "partitions", 4096),
        (0x10000, "firmware", 0x300000),
    ]:
        data = (build / (name + ".bin")).read_bytes()
        guard(0 < len(data) <= limit, "Image size out of range")
        if addr == 0x8000:
            layout = [struct.unpack_from("<HBBII", data, i * 32) for i in range(3)]
            guard(
                layout
                == [
                    (0x50AA, 0, 0, 0x10000, 0x300000),
                    (0x50AA, 1, 2, 0x410000, 0x6000),
                    (0x50AA, 1, 3, 0x420000, 0x10000),
                ]
                and data[96:98] == b"\xeb\xeb",
                "Unexpected partition layout",
            )
        else:
            guard(
                data[0] == 233
                and data[12:14] == b"\x09\x00"
                and hashlib.sha256(data[:-32]).digest() == data[-32:],
                "Invalid S3 image",
            )
        images.append((addr, data))
    return images


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["backup", "install", "restore"])
    p.add_argument("--port", required=True)
    p.add_argument("--backup", type=Path)
    p.add_argument(
        "--target", choices=("cardputer-adv", "stamp-s3a"), default="stamp-s3a"
    )
    args = p.parse_args()
    os.umask(0o077)
    found = [
        port
        for port in comports()
        if port.device == args.port
        and (port.vid, port.pid) == (0x303A, 0x1001)
        and port.serial_number
    ]
    guard(len(found) == 1, "Specify one Stamp-S3A USB JTAG port")
    serial = found[0].serial_number.lower()
    if args.action != "backup":
        data = load_backup(args.backup, serial)
        images = release(args.target) if args.action == "install" else [(0, data)]
    with esptool.detect_chip(args.port) as rom:
        identify(rom, serial)
        if args.action == "backup":
            backup(rom, serial)
            return
        if args.action == "install":
            esptool.verify_flash(rom, [(0, data)])
            if all(data[a : a + len(raw)] == raw for a, raw in images[:2]):
                images = images[2:]
        writer = rom.run_stub()
        esptool.attach_flash(writer)
        esptool.write_flash(writer, images)
        esptool.verify_flash(writer, images)
        esptool.reset_chip(writer)


if __name__ == "__main__":
    main()
