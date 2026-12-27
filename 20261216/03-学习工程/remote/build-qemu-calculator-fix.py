#!/usr/bin/env python3
"""Apply the checked-in calculator patch in a staging copy and build a HAP."""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(os.environ.get("SOURCE_DIR", ROOT / "source")).resolve()
CACHE = Path(os.environ.get("EDUOH_CACHE_DIR", ROOT / ".cache")).resolve()
REPO = SOURCE / "applications/standard/app_samples"
APP = REPO / "code/SuperFeature/DistributedAppDev/ArkTSDistributedCalc"
PATCH = ROOT / "patches/openharmony-5.1-calculator-sync.patch"
BASE_REVISION = "dbeaf350ec23d24f20003b1f513b9072b1eeba97"
STAGE = CACHE / "qemu-sync-fix"


def prepare_modules(node):
    """Install a pinned dependency graph; do not depend on an IDE's warm cache."""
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
    env["PATH"] = str(node.parent) + os.pathsep + env.get("PATH", "")
    logpath = STAGE / "dependencies.log"
    print("计算器依赖日志：" + str(logpath), flush=True)
    with logpath.open("w") as log:
        if pnpm is None:
            prefix = STAGE / "package-manager"
            run([node.parent / "npm", "install", "--prefix", prefix, "--ignore-scripts",
                 "--no-audit", "--no-fund", "--package-lock=false", "pnpm@7.30.0"], log, env=env)
            pnpm = prefix / "node_modules/pnpm"
        run([node, pnpm / "bin/pnpm.cjs", "install", "--frozen-lockfile", "--ignore-scripts",
             "--store-dir", CACHE / "home/.hvigor/caches"], log, cwd=directory, env=env)
    stamp.write_bytes(locked)
    return modules


def apply_patch(directory, strip=5):
    command = ["git", "apply", "-p" + str(strip)]
    if subprocess.run(command + ["--reverse", "--check", str(PATCH)], cwd=directory,
                      capture_output=True).returncode == 0:
        return "already applied"
    subprocess.run(command + ["--check", str(PATCH)], cwd=directory, check=True)
    subprocess.run(command + [str(PATCH)], cwd=directory, check=True)
    return "applied"


def run(command, log, cwd=None, env=None):
    log.write("\n$ " + shlex.join(map(str, command)) + "\n")
    log.flush()
    result = subprocess.run(list(map(str, command)), cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"命令失败（{result.returncode}），详见 {log.name}")


def main():
    parser = argparse.ArgumentParser(description="在独立目录应用计算器补丁、编译并签名，保留原源码和系统镜像。")
    parser.add_argument("--docker", action="store_true", help="在现有 eduoh 编译镜像内构建，使用其中的 Java")
    parser.add_argument("--image", default=os.environ.get("EDUOH_IMAGE", "eduoh-build:5.1"))
    parser.add_argument("--java", type=Path, help="本地 java 可执行文件，默认查找 PATH")
    parser.add_argument("--node-modules", type=Path, help="含 hvigor/hvigor-ohos-plugin 3.0.2 的 node_modules")
    parser.add_argument("--apply-only", action="store_true", help="仅将 patch 幂等应用到 source，适用于 IDE 自行编译")
    parser.add_argument("--preinstall", action="store_true", help="将成功构建的 HAP 发布到 source/out/eduoh，供产品打包")
    args = parser.parse_args()
    if args.apply_only:
        print(apply_patch(REPO, strip=1))
        return 0
    if args.docker:
        CACHE.mkdir(parents=True, exist_ok=True)
        command = ["docker", "run", "--rm", "--network", os.environ.get("DOCKER_NETWORK", "host"),
                   "--user", f"{os.getuid()}:{os.getgid()}",
                   "--mount", f"type=bind,src={ROOT},dst={ROOT}", "--workdir", str(ROOT),
                   "--mount", f"type=bind,src={SOURCE},dst=/workspace",
                   "--mount", f"type=bind,src={CACHE},dst=/cache",
                   "--env", "SOURCE_DIR=/workspace", "--env", "EDUOH_CACHE_DIR=/cache"]
        for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy",
                     "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
            if name in os.environ:
                command += ["--env", name]
        if args.node_modules:
            command += ["--mount", f"type=bind,src={args.node_modules.resolve()},dst=/eduoh-node-modules,readonly"]
        command += ["--entrypoint", "python3", args.image, str(Path(__file__).resolve())]
        if args.node_modules:
            command += ["--node-modules", "/eduoh-node-modules"]
        if args.preinstall:
            command += ["--preinstall"]
        return subprocess.run(command).returncode
    java = args.java.resolve() if args.java else shutil.which("java")
    if not java or not Path(java).is_file():
        raise RuntimeError("缺少 Java。使用 python3 scripts/build-qemu-calculator-fix.py --docker，或指定 --java。")
    node = SOURCE / "prebuilts/build-tools/common/nodejs/node-v16.20.2-linux-x64/bin/node"
    sdk = SOURCE / "prebuilts/ohos-sdk/linux"
    if not node.is_file() or not (sdk / "18/ets").is_dir():
        raise RuntimeError("缺少 Node 16 或 SDK 18；请先运行 ./eduoh prebuilts，再运行 ./eduoh calculator。")
    modules = args.node_modules.resolve() if args.node_modules else prepare_modules(node)
    versions = {name: json.loads((modules / "@ohos" / name / "package.json").read_text())["version"]
                for name in ("hvigor", "hvigor-ohos-plugin")}
    if any(version != "3.0.2" for version in versions.values()):
        raise RuntimeError("此构建脚本使用经过验证的 hvigor 3.0.2；发现 " + str(versions))
    project = STAGE / "calculator"
    project.mkdir(parents=True, exist_ok=True)
    shutil.copytree(APP, project, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".git", "build", ".hvigor", "oh_modules", "node_modules"))
    state = apply_patch(project)
    link = project / "node_modules"
    if link.is_symlink():
        link.unlink()
    link.symlink_to(modules, target_is_directory=True)
    # Only the build copy uses the cached command-line plugin and the installed
    # 5.1/API18 compiler. The application still targets API14, like the image HAP.
    (project / "hvigor/hvigor-config.json5").write_text(json.dumps({
        "modelVersion": "3.0.2", "dependencies": {},
        "environment": {"hvigorUserHome": str(STAGE / "hvigor-home")}}))
    (project / "oh-package.json5").write_text(json.dumps({
        "modelVersion": "3.0.2", "name": "eduoh-calc", "version": "1.0.0", "dependencies": {}}))
    (project / "local.properties").write_text("sdk.dir=" + str(sdk) + "\n")
    (project / "build-profile.json5").write_text(json.dumps({
        "app": {"products": [{"name": "default", "compileSdkVersion": 18,
                               "compatibleSdkVersion": 14, "targetSdkVersion": 14, "runtimeOS": "OpenHarmony"}],
                "signingConfigs": []},
        "modules": [{"name": "entry", "srcPath": "./entry",
                     "targets": [{"name": "default", "applyToProducts": ["default"]}]}]}))
    # Hvigor 3 creates its daemon logger even with --no-daemon. Redirect that
    # task-local log in workers too, without changing HOME or the cached tools.
    preload = STAGE / "hvigor-preload.cjs"
    preload.write_text('const path=require("path"); const base=process.env.EDUOH_HVIGOR_DIR; '
                       'if(base){const dc=require(path.join(base,"src/base/daemon/const/daemon-const.js")); '
                       'dc.DAEMON_LOG_PATH=process.env.EDUOH_HVIGOR_LOG_DIR;}\n')
    env = os.environ.copy()
    env.update(EDUOH_HVIGOR_DIR=str(modules / "@ohos/hvigor"),
               EDUOH_HVIGOR_LOG_DIR=str(STAGE / "hvigor-home/log"),
               NODE_OPTIONS="--require=" + shlex.quote(str(preload)))
    env["PATH"] = str(Path(java).parent) + os.pathsep + str(node.parent) + os.pathsep + env.get("PATH", "")
    artifact = STAGE / "Calc_Demo.hap"
    temporary = STAGE / "Calc_Demo-new.hap"
    temporary.unlink(missing_ok=True)
    logpath = STAGE / "build.log"
    print("构建日志：" + str(logpath), flush=True)
    with logpath.open("w") as log:
        run([node, modules / "@ohos/hvigor/bin/hvigor-simple.js", "--no-daemon", "--no-parallel",
             "--mode", "module", "-p", "product=default", "-p", "module=entry@default", "assembleHap"],
            log, cwd=project, env=env)
        run([node, ROOT / "scripts/test-qemu-calculator-fix.cjs", project], log)
        run([java, "-jar", sdk / "18/toolchains/lib/hap-sign-tool.jar", "sign-app", "-mode", "localSign",
             "-keyAlias", "openharmony application release", "-signAlg", "SHA256withECDSA",
             "-appCertFile", SOURCE / "developtools/hapsigner/dist/OpenHarmonyApplication.pem",
             "-profileFile", project / "signature/Calc_Demo.p7b",
             "-inFile", project / "entry/build/default/outputs/default/entry-default-unsigned.hap",
             "-keystoreFile", sdk / "18/toolchains/lib/OpenHarmony.p12", "-outFile", temporary,
             # Public OpenHarmony development keystore, shipped with the SDK.
             "-keyPwd", "123456", "-keystorePwd", "123456"], log)
    if not temporary.is_file() or "sign-app success" not in logpath.read_text(errors="replace"):
        raise RuntimeError("签名未生成安装包，详见 " + str(logpath))
    with zipfile.ZipFile(temporary) as hap:
        app = json.loads(hap.read("module.json"))["app"]
    temporary.replace(artifact)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    (STAGE / "build-info.json").write_text(json.dumps({
        "patch": str(PATCH.relative_to(ROOT)), "patch_base_revision": BASE_REVISION,
        "source_revision": revision, "patch_state": state, "tools": versions,
        "sdk": "5.1.0.107/API18", "app": app, "artifact": str(artifact)}, indent=2) + "\n")
    if args.preinstall:
        output = SOURCE / "out/eduoh"
        output.mkdir(parents=True, exist_ok=True)
        pending = output / "Calc_Demo.hap.tmp"
        shutil.copyfile(artifact, pending)
        pending.replace(output / "Calc_Demo.hap")
        shutil.copyfile(STAGE / "build-info.json", output / "calculator-build.json")
        print("预装包：" + str(output / "Calc_Demo.hap"), flush=True)
    print("安装包：" + str(artifact), flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print("构建失败：" + str(error), file=sys.stderr)
        raise SystemExit(1)
