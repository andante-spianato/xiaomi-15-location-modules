"""Build dada location modules from a user-supplied, hash-checked CN firmware APK."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
ROM = "OS3.0.307.0.WOCCNXM"
FUSED = "FusedLocationProvider"
NETWORK = "MetokNLP"
HASHES = {
    FUSED: "67e8b929b1284aa8c0c57ff07e4ae15010f1ec961f57f71bd76501a814df6912",
    NETWORK: "846c84ea6468d3e3e6e71496ec3ac0fb91760ced00427e7c062e5da01384e8d3",
}


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def executable(directory, name):
    return directory / (name + ".exe" if os.name == "nt" else name)


def sign(args, unsigned, signed):
    java = executable(args.jdk / "bin", "java")
    signer = (java, "-jar", args.build_tools / "lib/apksigner.jar")
    options = ["--ks-pass", "env:LOCATION_KS_PASS"] if "LOCATION_KS_PASS" in os.environ else []
    run(*signer, "sign", "--ks", args.keystore, "--ks-key-alias", args.alias, *options,
        "--out", signed, unsigned)
    run(*signer, "verify", "--verbose", signed)


def build_overlay(args, work):
    aapt = executable(args.build_tools, "aapt2")
    source = ROOT / "overlay"
    resources = work / "resources.zip"
    unsigned = work / "unsigned.apk"
    signed = work / "DadaFusedPolicy.apk"
    run(aapt, "compile", "--dir", source / "res", "-o", resources)
    run(aapt, "link", "-I", args.android_jar, "--manifest", source / "AndroidManifest.xml",
        "--no-resource-deduping", "--no-resource-removal", "-o", unsigned, resources)
    sign(args, unsigned, signed)
    return signed


def build_probe(args, work):
    source = ROOT / "probe"
    classes = work / "classes"
    dex = work / "dex"
    classes.mkdir()
    dex.mkdir()
    javac = executable(args.jdk / "bin", "javac")
    run(javac, "--release", "8", "-encoding", "UTF-8", "-classpath", args.android_jar,
        "-d", classes, source / "src/Probe.java")
    class_jar = work / "classes.jar"
    with ZipFile(class_jar, "w") as archive:
        for file in classes.rglob("*.class"):
            archive.write(file, file.relative_to(classes))
    run(executable(args.jdk / "bin", "java"), "-cp", args.build_tools / "lib/d8.jar",
        "com.android.tools.r8.D8", "--min-api", "31", "--lib", args.android_jar,
        "--output", dex, class_jar)
    unsigned = work / "probe-unsigned.apk"
    run(executable(args.build_tools, "aapt2"), "link", "-I", args.android_jar,
        "--manifest", source / "AndroidManifest.xml", "-o", unsigned)
    with ZipFile(unsigned, "a") as archive:
        archive.write(dex / "classes.dex", "classes.dex")
    aligned = work / "aligned.apk"
    run(executable(args.build_tools, "zipalign"), "-f", "4", unsigned, aligned)
    signed = work / "Probe.apk"
    sign(args, aligned, signed)
    return signed


def check_line(path, digest):
    return f'[ "$(sha256sum "$MODPATH/{path}" | cut -d " " -f 1)" = "{digest}" ] || abort "Checksum mismatch: {path}"\n'


def build_module(args, work, policy_apk=None):
    fused = args.target == "fused"
    name = FUSED if fused else NETWORK
    stock = args.apk.read_bytes()
    if hashlib.sha256(stock).hexdigest() != HASHES[name]:
        raise ValueError(f"Wrong {name} APK for {ROM}")
    module_id = f"dada_stock_{args.target}_location"
    version = 2 if fused else 1
    parent = "app" if fused else "priv-app"
    folder = f"system/product/{parent}/{name}"
    apk_path = f"{folder}/{name}.apk"
    result = work / f"{module_id}_v{version}.zip"
    checks = (f'[ "$(getprop ro.product.device)" = dada ] || abort "Requires dada"\n'
              f'[ "$(getprop ro.build.version.incremental)" = "{ROM}" ] || abort "Requires {ROM}"\n'
              + check_line(apk_path, HASHES[name]))
    with ZipFile(result, "w", ZIP_DEFLATED) as module:
        module.writestr(apk_path, stock)
        with ZipFile(io.BytesIO(stock)) as original:
            for path in original.namelist():
                if path.startswith("lib/arm64-v8a/") and path.endswith(".so"):
                    module.writestr(f"{folder}/lib/arm64/{Path(path).name}", original.read(path))
        if fused:
            policy = policy_apk if policy_apk is not None else build_overlay(args, work)
            path = "system/product/overlay/DadaFusedPolicy.apk"
            module.write(policy, path)
            checks += check_line(path, hashlib.sha256(policy.read_bytes()).hexdigest())
        else:
            module.writestr("action.sh", (ROOT / "network/action.sh").read_text(encoding="utf-8"))
        module.writestr("customize.sh", checks)
        module.writestr("module.prop",
                        f"id={module_id}\nname=Xiaomi 15 stock {args.target} location\n"
                        f"version={ROM}-{version}\nversionCode={version}\nauthor=local\n"
                        f"description=Stock {args.target} location support for dada.\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="target", required=True)
    for name in ("fused", "network", "probe"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--out", type=Path, default=ROOT / "out")
        if name != "probe":
            cmd.add_argument("--apk", type=Path, required=True)
        if name != "network":
            for option in ("--build-tools", "--android-jar", "--jdk", "--keystore"):
                cmd.add_argument(option, type=Path, required=True)
            cmd.add_argument("--alias", required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out) as directory:
        work = Path(directory)
        result = build_probe(args, work) if args.target == "probe" else build_module(args, work)
        with ZipFile(result) as archive:
            bad = archive.testzip()
            if bad:
                raise ValueError(f"Corrupt ZIP entry: {bad}")
        final = args.out / result.name
        result.replace(final)
        print(final)


if __name__ == "__main__":
    main()
