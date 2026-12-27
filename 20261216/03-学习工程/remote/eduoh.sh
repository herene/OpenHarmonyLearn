#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
IMAGE=${EDUOH_IMAGE:-eduoh-build:5.1-stu05}
NETWORK=${DOCKER_NETWORK:-host}

usage() {
    cat <<'EOF'
用法：./eduoh <命令> [附加参数]

  image       构建 Ubuntu 22.04 编译镜像；附加参数传给 docker build
  all         同步、下载工具链、应用补丁、构建计算器和系统；附加参数传给 build.sh
  sync        初始化 manifest、repo sync、拉取 LFS
  prebuilts   下载预编译工具链；附加参数传给 prebuilts_download.sh
  patch       幂等应用本地补丁；--check 仅检查是否可应用
  calculator  应用补丁并构建计算器预装包（首次自动准备 SDK 和依赖）
  build       应用补丁、构建计算器，再增量编译系统；附加参数传给 build.sh
  shell       进入编译环境；也可使用 shell -lc '命令'
  doctor      检查容器内的编译环境
  help        显示帮助

常用环境变量：
  SOURCE_DIR    源码和输出目录，默认 ./source（相对于本脚本）
  STATE_DIR     用户配置、下载缓存和 ccache 目录，默认 ./.cache（相对于本脚本）
  PRODUCT_NAME  默认 x86_64_virt；可指定 arm64_virt
  SYNC_JOBS     默认 32；BUILD_JOBS 可限制编译并发
  APT_MIRROR    构建镜像时可选的 Ubuntu 软件源

示例：
  ./eduoh image
  ./eduoh all
  BUILD_JOBS=16 ./eduoh build
EOF
}

action=${1:-help}
if (($#)); then shift; fi
case "$action" in
    help|-h|--help) usage; exit 0 ;;
    image|all|sync|prebuilts|patch|calculator|build|shell|doctor) ;;
    *) printf '未知命令：%s\n' "$action" >&2; usage >&2; exit 2 ;;
esac

if ! command -v docker >/dev/null; then
    echo '请先安装 Docker Engine。' >&2
    exit 1
fi
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
    echo '此环境使用 x86_64 主机工具链，请在 Linux x86_64 主机运行。' >&2
    exit 1
fi
if [[ $(id -u) == 0 ]]; then
    echo '请用有 Docker 权限的普通用户运行，以便编译输出归当前用户所有。' >&2
    exit 1
fi
if ! docker info >/dev/null; then
    echo '无法连接 Docker daemon，请检查服务是否启动以及当前用户的 Docker 权限。' >&2
    exit 1
fi

# Explicitly forward both proxy spellings. Docker's host network lets Linux
# containers reach a host proxy bound to 127.0.0.1.
proxy_args=()
build_proxy_args=()
for lower in http_proxy https_proxy all_proxy no_proxy; do
    upper=${lower^^}
    value=${!lower:-${!upper:-}}
    if [[ -n "$value" ]]; then
        proxy_args+=(--env "$lower=$value" --env "$upper=$value")
        build_proxy_args+=(--build-arg "$lower=$value" --build-arg "$upper=$value")
    fi
done

build_image() {
    docker build --platform linux/amd64 --network "$NETWORK" \
        --build-arg "BUILDER_UID=$(id -u)" \
        --build-arg "BUILDER_GID=$(id -g)" \
        --build-arg "APT_MIRROR=${APT_MIRROR:-}" \
        "${build_proxy_args[@]}" --tag "$IMAGE" "$@" "$PROJECT_DIR"
}

if [[ "$action" == image ]]; then
    build_image "$@"
    exit 0
fi
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    build_image
fi

SOURCE_DIR=${SOURCE_DIR:-$PROJECT_DIR/source}
STATE_DIR=${STATE_DIR:-$PROJECT_DIR/.cache}
mkdir -p -- "$SOURCE_DIR" "$STATE_DIR/home" "$STATE_DIR/ccache" "$STATE_DIR/prebuilts"
SOURCE_DIR=$(cd -- "$SOURCE_DIR" && pwd)
STATE_DIR=$(cd -- "$STATE_DIR" && pwd)
for directory in "$SOURCE_DIR" "$STATE_DIR/home" "$STATE_DIR/ccache" "$STATE_DIR/prebuilts"; do
    if [[ ! -w "$directory" ]]; then
        printf '目录不可写：%s\n' "$directory" >&2
        exit 1
    fi
done

run_args=(--rm --init --platform linux/amd64 --network "$NETWORK"
    --user "$(id -u):$(id -g)" --shm-size 2g --ulimit nofile=65536:65536
    --mount "type=bind,src=$SOURCE_DIR,dst=/workspace"
    --mount "type=bind,src=$STATE_DIR/home,dst=/home/builder"
    --mount "type=bind,src=$STATE_DIR/ccache,dst=/ccache"
    --mount "type=bind,src=$STATE_DIR/prebuilts,dst=/openharmony_prebuilts"
    --mount "type=bind,src=$STATE_DIR,dst=/cache"
    --mount "type=bind,src=$PROJECT_DIR/scripts,dst=/opt/eduoh/scripts,readonly"
    --mount "type=bind,src=$PROJECT_DIR/patches,dst=/opt/eduoh/patches,readonly"
    --env HOME=/home/builder --env EDUOH_CACHE_DIR=/cache
    "${proxy_args[@]}")
if [[ -t 0 && -t 1 ]]; then
    run_args+=(-it)
fi
for variable in MANIFEST_URL MANIFEST_BRANCH MANIFEST_FILE REPO_URL SYNC_JOBS \
    PRODUCT_NAME BUILD_JOBS CCACHE_MAXSIZE OH_GIT_NAME OH_GIT_EMAIL; do
    if [[ -v "$variable" ]]; then
        run_args+=(--env "$variable")
    fi
done

# Always run the current checked-in workflow, including with an existing image.
exec docker run "${run_args[@]}" --entrypoint /bin/bash "$IMAGE" /opt/eduoh/scripts/compile.sh "$action" "$@"
