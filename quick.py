"""Package both modules from a local fastboot ROM or an APK directory, without an Android SDK."""
import argparse
from hashlib import sha256
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from urllib.request import urlopen
from zipfile import ZipFile

from build import ROOT, FUSED, NETWORK, HASHES, build_module
from firmware import extract_partition
from official import official_apks

POLICY_HASH = "35259d99676970d5fb5e92e4dcf79a06578f8802c2d1b4908d30b848b910633b"
TOOL_URL = ("https://github.com/sekaiacg/erofs-tools/releases/download/v1.9.4-261112/"
            "erofs-tools-v1.9.4-gf36cadb5-261112-Cygwin_x86_64.zip")
TOOL_HASH = "6df4e2c29a1ad1dc681c4bb02c0f4ae3986a5090638b5e2ad246fbf59c272504"
PATHS = {FUSED: f"/app/{FUSED}/{FUSED}.apk", NETWORK: f"/priv-app/{NETWORK}/{NETWORK}.apk"}


def windows_tool(work):
    cache = Path(os.environ["LOCALAPPDATA"]) / "DadaLocationKit"
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / (TOOL_HASH + ".zip")
    if not archive.exists() or sha256(archive.read_bytes()).hexdigest() != TOOL_HASH:
        print("正在从 GitHub 下载 4.4 MB 的 EROFS 提取工具…", flush=True)
        with urlopen(TOOL_URL, timeout=60) as response:
            data = response.read(5_000_001)
        if sha256(data).hexdigest() != TOOL_HASH:
            raise ValueError("EROFS 工具下载校验失败")
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(archive)
    with ZipFile(archive) as bundle:
        for name in ("cygwin1.dll", "dump.erofs.exe"):
            (work / name).write_bytes(bundle.read(name))
    return work / "dump.erofs.exe"


def apk_file(source, name, work):
    direct = source / (name + ".apk")
    if direct.is_file():
        return direct
    product = source / PATHS[name].lstrip("/")
    if product.is_file():
        return product
    module = "fused" if name == FUSED else "network"
    for archive in sorted(source.glob(f"dada_stock_{module}_location*.zip")):
        with ZipFile(archive) as old:
            entry = "system/product" + PATHS[name]
            if entry not in old.namelist() or old.getinfo(entry).file_size > 8 * 1024**2:
                continue
            data = old.read(entry)
            if sha256(data).hexdigest() == HASHES[name]:
                result = work / (name + ".apk")
                result.write_bytes(data)
                return result
    return direct


def phone_apks(work, serial):
    adb = shutil.which("adb")
    if not adb:
        raise OSError("手机模式需要 Android platform-tools，请将 adb 加入 PATH")
    command = [adb, "-s", serial] if serial else [adb]
    for prop, expected in (("ro.product.device", "dada"), ("ro.build.version.incremental", "OS3.0.307.0.WOCCNXM")):
        value = subprocess.check_output([*command, "shell", "getprop", prop], text=True).strip()
        if value != expected:
            raise ValueError(f"手机的 {prop} 与支持的版本不匹配")
    apks = {}
    for name, path in PATHS.items():
        dest = work / (name + ".apk")
        pull = subprocess.run([*command, "pull", "/product" + path, str(dest)], capture_output=True)
        if pull.returncode:
            raise OSError(f"无法从手机读取 {name}.apk，请选择包含两份原厂文件的来源")
        apks[name] = dest
    return apks


def package(source, output, policy, serial=None, official=False):
    if not policy.is_file() or sha256(policy.read_bytes()).hexdigest() != POLICY_HASH:
        raise ValueError("需要本项目 Release 提供的 DadaFusedPolicy.apk，可用 --policy 指定")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp).resolve()
        if official:
            apks = official_apks(work)
        elif source is None:
            apks = phone_apks(work, serial)
        elif source.is_dir():
            apks = {name: apk_file(source, name, work) for name in PATHS}
        else:
            tool = windows_tool(work) if sys.platform == "win32" else shutil.which("dump.erofs")
            if not tool:
                raise OSError("请安装带 --cat 功能的 erofs-utils，或改用 APK 目录")
            print("正在读取国行线刷包并校验 product 分区…", flush=True)
            image = extract_partition(source, work)
            apks = {}
            for name, path in PATHS.items():
                dest = work / (name + ".apk")
                with dest.open("wb") as file:
                    subprocess.run([tool, "--cat", "--path=" + path, image.name],
                                   cwd=work, stdout=file, check=True)
                apks[name] = dest
            image.unlink()
        # Finish validating both inputs before replacing any prior module ZIP.
        for name, apk in apks.items():
            if not apk.is_file() or sha256(apk.read_bytes()).hexdigest() != HASHES[name]:
                raise ValueError(f"缺少匹配版本的 {name}.apk")
        results = []
        for name, target in ((FUSED, "fused"), (NETWORK, "network")):
            args = SimpleNamespace(target=target, apk=apks[name])
            result = build_module(args, work, policy_apk=policy)
            with ZipFile(result) as archive:
                if archive.testzip():
                    raise ValueError("模块 ZIP 校验失败")
            results.append(result)
        for result in results:
            print(result.replace(output / result.name))


def interactive():
    import tkinter as tk
    from tkinter import filedialog, messagebox
    root = tk.Tk()
    root.title("小米 15 定位模块")
    root.resizable(False, False)
    choice = tk.StringVar()
    for label, mode in (("从小米官方下载所需数据（5.36 MiB）", "official"),
                        ("从已连接的同版手机读取（需要 ADB）", "phone"),
                        ("选择原厂 APK 或旧模块 ZIP 所在目录", "folder"),
                        ("选择国行线刷包（.tgz / .tar / super.img）", "rom")):
        tk.Button(root, text=label, width=46, command=lambda m=mode: choice.set(m)).pack(padx=16, pady=6)
    root.protocol("WM_DELETE_WINDOW", lambda: choice.set("cancel"))
    root.wait_variable(choice)
    root.withdraw()
    try:
        mode = choice.get()
        if mode == "cancel":
            return
        source = None
        if mode not in ("phone", "official"):
            value = (filedialog.askdirectory(title="选择 APK 或旧模块所在目录") if mode == "folder"
                     else filedialog.askopenfilename(title="选择国行线刷包"))
            if not value:
                return
            source = Path(value)
        output = filedialog.askdirectory(title="选择两个 Magisk ZIP 的保存目录")
        if output:
            package(source, Path(output), ROOT / "DadaFusedPolicy.apk", official=mode == "official")
            messagebox.showinfo("打包完成", f"两个模块已保存到\n{output}\n可在 Magisk 中分别安装。")
    except Exception as error:
        messagebox.showerror("打包失败", str(error))
        raise
    finally:
        root.destroy()


def main():
    if len(sys.argv) == 1:
        interactive()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("source", nargs="?", type=Path, help="国行线刷包、super.img 或 APK/旧 ZIP 目录")
    group.add_argument("--adb", action="store_true", help="从 USB 调试已授权的同版手机只读提取原厂 APK")
    group.add_argument("--official", action="store_true", help="从小米官方 OTA 分段下载 5.36 MiB，生成两个模块")
    parser.add_argument("--serial", help="多设备时指定 ADB 设备")
    parser.add_argument("--out", type=Path, default=Path.cwd() / "out")
    parser.add_argument("--policy", type=Path, default=ROOT / "DadaFusedPolicy.apk")
    args = parser.parse_args()
    if args.serial and not args.adb:
        parser.error("--serial 仅用于 --adb")
    package(args.source, args.out, args.policy, args.serial, official=args.official)


if __name__ == "__main__":
    main()
