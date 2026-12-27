#!/usr/bin/env python3
"""Build and sign the my-flower HAP using the course SDK and Hvigor 3.0.2."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parents[1]
SOURCE = Path(os.environ.get("SOURCE_DIR", ROOT / "source")).resolve()
CACHE = ROOT / ".cache"
STAGE = CACHE / "qemu-sync-fix"
MODULES = STAGE / "dependencies" / "node_modules"
SDK = SOURCE / "prebuilts/ohos-sdk/linux"
NODE = SOURCE / "prebuilts/build-tools/common/nodejs/node-v16.20.2-linux-x64/bin/node"
SIGN = SOURCE / "developtools/hapsigner/dist"
JAR = SDK / "18/toolchains/lib/hap-sign-tool.jar"
JAVA = shutil.which("java")
BUNDLE = "com.eduoh.network"


def run(command, log, cwd=None, env=None):
    command = list(map(str, command))
    log.write("\n$ " + shlex.join(command) + "\n")
    log.flush()
    print("$ " + shlex.join(command), flush=True)
    result = subprocess.run(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}), see {log.name}")


def prepare_modules():
    """Install a pinned Hvigor dependency graph; reuse it when already complete."""
    config = ROOT / "scripts/calculator-tools"
    directory = STAGE / "dependencies"
    directory.mkdir(parents=True, exist_ok=True)
    locked = (config / "pnpm-lock.yaml").read_bytes()
    stamp = directory / ".installed-lock.yaml"
    modules = directory / "node_modules"
    if (stamp.is_file() and stamp.read_bytes() == locked and
            all((modules / "@ohos" / name / "package.json").is_file()
                for name in ("hvigor", "hvigor-ohos-plugin"))):
        return modules
    for name in ("package.json", "pnpm-lock.yaml", ".npmrc"):
        shutil.copyfile(config / name, directory / name)
    candidates = [CACHE / "home/.hvigor/wrapper/tools/node_modules/pnpm",
                  STAGE / "package-manager/node_modules/pnpm"]
    pnpm = next((p for p in candidates if (p / "package.json").is_file() and
                 json.loads((p / "package.json").read_text())["version"] == "7.30.0"), None)
    env = os.environ.copy()
    env["PATH"] = str(NODE.parent) + os.pathsep + env.get("PATH", "")
    logpath = STAGE / "dependencies.log"
    print("dependency log: " + str(logpath), flush=True)
    with logpath.open("w") as log:
        if pnpm is None:
            prefix = STAGE / "package-manager"
            run([NODE.parent / "npm", "install", "--prefix", prefix, "--ignore-scripts",
                 "--no-audit", "--no-fund", "--package-lock=false", "pnpm@7.30.0"], log, env=env)
            pnpm = prefix / "node_modules/pnpm"
        run([NODE, pnpm / "bin/pnpm.cjs", "install", "--frozen-lockfile", "--ignore-scripts",
             "--store-dir", CACHE / "home/.hvigor/caches"], log, cwd=directory, env=env)
    stamp.write_bytes(locked)
    return modules


def main():
    for p in [NODE, SDK / "18/ets", JAR, SIGN / "OpenHarmony.p12",
              SIGN / "OpenHarmonyApplication.pem", SIGN / "OpenHarmonyProfileRelease.pem",
              SIGN / "UnsgnedReleasedProfileTemplate.json"]:
        if not p.exists():
            raise SystemExit("missing tool: " + str(p))
    if not JAVA:
        raise SystemExit("java is not available in PATH")
    modules = prepare_modules()
    for p in [modules / "@ohos/hvigor/package.json",
              modules / "@ohos/hvigor-ohos-plugin/package.json"]:
        if not p.exists():
            raise SystemExit("missing prepared tool: " + str(p))

    for name in ["logs", "dist", "signature", ".cache", "hvigor"]:
        (APP / name).mkdir(exist_ok=True)

    link = APP / "node_modules"
    if link.is_symlink() or link.exists():
        if link.is_dir() and not link.is_symlink():
            shutil.rmtree(link)
        else:
            link.unlink()
    link.symlink_to(modules, target_is_directory=True)

    (APP / "local.properties").write_text("sdk.dir=" + str(SDK) + "\n")
    (APP / "hvigor/hvigor-config.json5").write_text(json.dumps({
        "modelVersion": "3.0.2", "dependencies": {},
        "environment": {"hvigorUserHome": str(APP / ".cache/hvigor-home")}}))
    preload = APP / ".cache/hvigor-preload.cjs"
    preload.write_text(
        'const path=require("path");'
        'const dc=require(path.join(process.env.EDUOH_HVIGOR_DIR,'
        '"src/base/daemon/const/daemon-const.js"));'
        'dc.DAEMON_LOG_PATH=process.env.EDUOH_HVIGOR_LOG_DIR;\n')

    env = os.environ.copy()
    env.update(
        EDUOH_HVIGOR_DIR=str(modules / "@ohos/hvigor"),
        EDUOH_HVIGOR_LOG_DIR=str(APP / ".cache/hvigor-home/log"),
        NODE_OPTIONS="--require=" + shlex.quote(str(preload)),)
    env["PATH"] = str(NODE.parent) + os.pathsep + str(Path(JAVA).parent) + os.pathsep + env.get("PATH", "")

    template = json.loads((SIGN / "UnsgnedReleasedProfileTemplate.json").read_text())
    template["uuid"] = str(uuid.uuid4())
    template["validity"] = {
        "not-before": int(time.time()) - 86400,
        "not-after": int(time.time()) + 315360000,
    }
    template["bundle-info"]["bundle-name"] = BUNDLE
    template["bundle-info"]["apl"] = "normal"
    template["acls"]["allowed-acls"] = []
    profile_path = APP / "signature/my-flower-profile.json"
    profile_path.write_text(json.dumps(template, indent=2))

    pending = APP / "dist/my-flower-pending.hap"
    pending.unlink(missing_ok=True)
    artifact = APP / "dist/my-flower-signed.hap"
    unsigned = APP / "entry/build/default/outputs/default/entry-default-unsigned.hap"

    with (APP / "logs/build.log").open("w") as log:
        run([NODE, modules / "@ohos/hvigor/bin/hvigor-simple.js",
             "--no-daemon", "--no-parallel", "--mode", "module",
             "-p", "product=default", "-p", "module=entry@default", "assembleHap"],
            log, cwd=APP, env=env)
        run([JAVA, "-jar", JAR, "sign-profile", "-mode", "localSign",
             "-keyAlias", "openharmony application profile release",
             "-signAlg", "SHA256withECDSA",
             "-profileCertFile", SIGN / "OpenHarmonyProfileRelease.pem",
             "-inFile", profile_path,
             "-keystoreFile", SIGN / "OpenHarmony.p12",
             "-outFile", APP / "signature/my-flower.p7b",
             "-keyPwd", "123456", "-keystorePwd", "123456"], log, env=env)
        run([JAVA, "-jar", JAR, "sign-app", "-mode", "localSign",
             "-keyAlias", "openharmony application release",
             "-signAlg", "SHA256withECDSA",
             "-appCertFile", SIGN / "OpenHarmonyApplication.pem",
             "-profileFile", APP / "signature/my-flower.p7b",
             "-inFile", unsigned, "-keystoreFile", SIGN / "OpenHarmony.p12",
             "-outFile", pending,
             "-keyPwd", "123456", "-keystorePwd", "123456"], log, env=env)

    if not pending.is_file() or pending.stat().st_size == 0:
        raise SystemExit("no signed HAP produced; inspect logs/build.log")
    with zipfile.ZipFile(pending) as hap:
        module = json.loads(hap.read("module.json"))
        if module["app"]["bundleName"] != BUNDLE:
            raise SystemExit("unexpected bundle name: " + str(module["app"]["bundleName"]))
    pending.replace(artifact)
    print("SIGNED HAP: " + str(artifact), flush=True)


if __name__ == "__main__":
    main()
