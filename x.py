#!/usr/bin/env python3

import argparse
import os
import subprocess
import tomllib
from collections import namedtuple
from typing import NamedTuple
from urllib import request


def load_versions():
    with open("versions.toml", "rb") as f:
        versions = tomllib.load(f)
        rust_version = versions["rust"]
        rustup_version = versions["rustup"]
    return rust_version, rustup_version


def write_versions(rust_version, rustup_version):
    with open("versions.toml", "w") as f:
        f.write(f'rust = "{rust_version}"\n')
        f.write(f'rustup = "{rustup_version}"\n')


rust_version, rustup_version = load_versions()
Channel = namedtuple("Channel", ["name", "rust_version"])
stable = Channel("stable", rust_version)
nightly = Channel("nightly", "nightly")
supported_channels = [stable, nightly]

DebianArch = namedtuple("DebianArch", ["bashbrew", "dpkg", "qemu", "rust"])

debian_arches = {
    "amd64": DebianArch("amd64", "amd64", "linux/amd64", "x86_64-unknown-linux-gnu"),
    "arm32v7": DebianArch(
        "arm32v7", "armhf", "linux/arm/v7", "armv7-unknown-linux-gnueabihf"
    ),
    "arm64v8": DebianArch(
        "arm64v8", "arm64", "linux/arm64", "aarch64-unknown-linux-gnu"
    ),
    "i386": DebianArch("i386", "i386", "linux/386", "i686-unknown-linux-gnu"),
    "ppc64le": DebianArch(
        "ppc64le", "ppc64el", "linux/ppc64le", "powerpc64le-unknown-linux-gnu"
    ),
    "riscv64": DebianArch(
        "riscv64", "riscv64", "linux/riscv64", "riscv64gc-unknown-linux-gnu"
    ),
    "s390x": DebianArch("s390x", "s390x", "linux/s390x", "s390x-unknown-linux-gnu"),
}


class DebianRelease(NamedTuple):
    name: str
    arch_names: list[str]
    is_latest: bool = False

    @property
    def arches(self) -> list[DebianArch]:
        return [debian_arches[name] for name in self.arch_names]


debian_releases = [
    DebianRelease("bookworm", ["amd64", "arm32v7", "arm64v8", "i386", "ppc64le"]),
    DebianRelease(
        "trixie",
        ["amd64", "arm32v7", "arm64v8", "i386", "ppc64le", "s390x", "riscv64"],
        is_latest=True,
    ),
]

AlpineArch = namedtuple("AlpineArch", ["bashbrew", "apk", "qemu", "rust"])

alpine_arches = [
    AlpineArch("amd64", "x86_64", "linux/amd64", "x86_64-unknown-linux-musl"),
    AlpineArch("arm64v8", "aarch64", "linux/arm64", "aarch64-unknown-linux-musl"),
    AlpineArch("ppc64le", "ppc64le", "linux/ppc64le", "powerpc64le-unknown-linux-musl"),
    AlpineArch("riscv64", "riscv64", "linux/riscv64", "riscv64gc-unknown-linux-musl"),
]


class AlpineRelease(NamedTuple):
    version: str
    is_latest: bool = False


alpine_releases = [
    AlpineRelease("3.22"),
    AlpineRelease("3.23"),
    AlpineRelease("3.24"),
    AlpineRelease("3.25", is_latest=True),
]

UbuntuArch = namedtuple("UbuntuArch", ["bashbrew", "dpkg", "qemu", "rust"])

ubuntu_arches = [
    UbuntuArch("amd64", "amd64", "linux/amd64", "x86_64-unknown-linux-gnu"),
    UbuntuArch("arm64v8", "arm64", "linux/arm64", "aarch64-unknown-linux-gnu"),
    UbuntuArch("ppc64le", "ppc64el", "linux/ppc64le", "powerpc64le-unknown-linux-gnu"),
    UbuntuArch("riscv64", "riscv64", "linux/riscv64", "riscv64gc-unknown-linux-gnu"),
    UbuntuArch("s390x", "s390x", "linux/s390x", "s390x-unknown-linux-gnu"),
]


class UbuntuRelease(NamedTuple):
    name: str
    version: str
    is_latest: bool = False

    @property
    def arches(self) -> list[UbuntuArch]:
        # Official Images dropped support for `riscv64` on Ubuntu 25.10+
        ver = tuple(map(int, self.version.split(".")))
        return [
            arch
            for arch in ubuntu_arches
            if not (arch.bashbrew == "riscv64" and ver >= (25, 10))
        ]


ubuntu_releases = [
    UbuntuRelease("jammy", "22.04"),
    UbuntuRelease("noble", "24.04"),
    UbuntuRelease("resolute", "26.04", is_latest=True),
]


def rustup_hash(arch):
    url = f"https://static.rust-lang.org/rustup/archive/{rustup_version}/{arch}/rustup-init.sha256"
    with request.urlopen(url) as f:
        return f.read().decode("utf-8").split()[0]


def read_file(file):
    with open(file, "r") as f:
        return f.read()


def write_file(file, contents):
    dir = os.path.dirname(file)
    if dir and not os.path.exists(dir):
        os.makedirs(dir)
    with open(file, "w") as f:
        f.write(contents)


def update_debian():
    for release in debian_releases:
        arch_cases_str = arch_cases_start("$(dpkg --print-architecture)")
        for debian_arch in release.arches:
            arch_cases_str += arch_case(debian_arch.dpkg, debian_arch.rust)
        arch_cases_str += arch_cases_end()

        for channel in supported_channels:
            render_template(
                "Dockerfile-debian.template",
                channel.rust_version,
                release.name,
                arch_cases_str,
                f"{channel.name}/{release.name}/Dockerfile",
            )

            render_template(
                "Dockerfile-slim.template",
                channel.rust_version,
                release.name,
                arch_cases_str,
                f"{channel.name}/{release.name}/slim/Dockerfile",
            )


def update_alpine():
    arch_cases_str = arch_cases_start("$(apk --print-arch)")
    for arch in alpine_arches:
        arch_cases_str += arch_case(arch.apk, arch.rust)
    arch_cases_str += arch_cases_end()

    for release in alpine_releases:
        for channel in supported_channels:
            render_template(
                "Dockerfile-alpine.template",
                channel.rust_version,
                release.version,
                arch_cases_str,
                f"{channel.name}/alpine{release.version}/Dockerfile",
            )


def update_ubuntu():
    for release in ubuntu_releases:
        arch_cases_str = arch_cases_start("$(dpkg --print-architecture)")
        for ubuntu_arch in release.arches:
            arch_cases_str += arch_case(ubuntu_arch.dpkg, ubuntu_arch.rust)
        arch_cases_str += arch_cases_end()

        for channel in supported_channels:
            render_template(
                "Dockerfile-debian.template",
                channel.rust_version,
                release.name,
                arch_cases_str,
                f"{channel.name}/ubuntu/{release.version}/Dockerfile",
            )


def arch_cases_start(arch_cmd):
    start = f'arch="{arch_cmd}"; \\\n'
    start += '    case "$arch" in \\\n'
    return start


def arch_cases_end():
    end = ""
    end += "        *) \\\n"
    end += '            echo >&2 "unsupported architecture: $arch"; \\\n'
    end += "            exit 1; \\\n"
    end += "            ;; \\\n"
    end += "    esac"
    return end


def arch_case(distro_arch, rust_arch):
    rustup_sha256 = rustup_hash(rust_arch)
    arch_case_str = f"        '{distro_arch}') \\\n"
    arch_case_str += f"            rustArch='{rust_arch}'; \\\n"
    arch_case_str += f"            rustupSha256='{rustup_sha256}'; \\\n"
    arch_case_str += "            ;; \\\n"
    return arch_case_str


def render_template(template_path, rust_version, docker_tag, arch_cases, rendered_path):
    if rust_version == "nightly":
        rust_version_arg = "ARG RUST_VERSION=nightly\n"
        rust_version_value = "${RUST_VERSION}"
    else:
        rust_version_arg = ""
        rust_version_value = rust_version

    template = read_file(template_path)
    rendered = (
        template.replace("%%TAG%%", docker_tag)
        # We match with `\n` here so that the line is removed entirely if the argument is not needed
        .replace("%%RUST-VERSION-ARG%%\n", rust_version_arg)
        .replace("%%RUST-VERSION-VALUE%%", rust_version_value)
        .replace("%%RUSTUP-VERSION%%", rustup_version)
        .replace("%%ARCH-CASE%%", arch_cases)
    )
    write_file(rendered_path, rendered)


def update_ci():
    file = ".github/workflows/ci.yml"
    config = read_file(file)

    marker = "#RUST_VERSION\n"
    split = config.split(marker)
    rendered = (
        split[0]
        + marker
        + f"      RUST_VERSION: {stable.rust_version}\n"
        + marker
        + split[2]
    )

    versions = ""
    for release in debian_releases:
        versions += f"          - name: {release.name}\n"
        versions += f"            variant: {release.name}\n"
        versions += f"          - name: slim-{release.name}\n"
        versions += f"            variant: {release.name}/slim\n"

    for release in alpine_releases:
        versions += f"          - name: alpine{release.version}\n"
        versions += f"            variant: alpine{release.version}\n"

    for release in ubuntu_releases:
        versions += f"          - name: ubuntu-{release.version}\n"
        versions += f"            variant: ubuntu/{release.version}\n"

    marker = "#VERSIONS\n"
    split = rendered.split(marker)
    rendered = split[0] + marker + versions + marker + split[2]
    write_file(file, rendered)


def update_mirror_stable_ci():
    file = ".github/workflows/mirror_stable.yml"
    config = read_file(file)

    versions = ""
    for release in alpine_releases:
        tags = []
        for version_tag in version_tags():
            tags.append(f"{version_tag}-alpine{release.version}")
        tags.append(f"alpine{release.version}")
        if release.is_latest:
            for version_tag in version_tags():
                tags.append(f"{version_tag}-alpine")
            tags.append("alpine")

        versions += f"          - name: alpine{release.version}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"

    for release in ubuntu_releases:
        aliases = [f"ubuntu-{release.name}", f"ubuntu-{release.version}"]
        if release.is_latest:
            aliases.append("ubuntu")

        tags = []
        for alias in aliases:
            tags.extend(f"{version_tag}-{alias}" for version_tag in version_tags())
            tags.append(alias)

        versions += f"          - name: ubuntu-{release.version}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"
    for release in debian_releases:
        tags = []
        for version_tag in version_tags():
            tags.append(f"{version_tag}-{release.name}")
        tags.append(release.name)
        if release.is_latest:
            for version_tag in version_tags():
                tags.append(version_tag)
            tags.append("latest")

        versions += f"          - name: {release.name}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"

        tags = []
        for version_tag in version_tags():
            tags.append(f"{version_tag}-slim-{release.name}")
        tags.append(f"slim-{release.name}")
        if release.is_latest:
            for version_tag in version_tags():
                tags.append(f"{version_tag}-slim")
            tags.append("slim")

        versions += f"          - name: slim-{release.name}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"

    marker = "#VERSIONS\n"
    split = config.split(marker)
    rendered = split[0] + marker + versions + marker + split[2]
    write_file(file, rendered)


def update_nightly_ci():
    file = ".github/workflows/nightly.yml"
    config = read_file(file)

    versions = ""
    for release in debian_releases:
        platforms = ",".join(arch.qemu for arch in release.arches)

        tags = [f"nightly-{release.name}"]
        if release.is_latest:
            tags.append("nightly")

        versions += f"          - name: {release.name}\n"
        versions += f"            context: nightly/{release.name}\n"
        versions += f"            platforms: {platforms}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"

        versions += f"          - name: slim-{release.name}\n"
        versions += f"            context: nightly/{release.name}/slim\n"
        versions += f"            platforms: {platforms}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}-slim\n"

    for release in ubuntu_releases:
        platforms = ",".join(arch.qemu for arch in release.arches)

        tags = [
            f"nightly-ubuntu-{release.name}",
            f"nightly-ubuntu-{release.version}",
        ]
        if release.is_latest:
            tags.append("nightly-ubuntu")

        versions += f"          - name: ubuntu-{release.version}\n"
        versions += f"            context: nightly/ubuntu/{release.version}\n"
        versions += f"            platforms: {platforms}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"

    for release in alpine_releases:
        platforms = ",".join(arch.qemu for arch in alpine_arches)

        tags = [f"nightly-alpine{release.version}"]
        if release.is_latest:
            tags.append("nightly-alpine")

        versions += f"          - name: alpine{release.version}\n"
        versions += f"            context: nightly/alpine{release.version}\n"
        versions += f"            platforms: {platforms}\n"
        versions += "            tags: |\n"
        for tag in tags:
            versions += f"              {tag}\n"

    marker = "#VERSIONS\n"
    split = config.split(marker)
    rendered = split[0] + marker + versions + marker + split[2]
    write_file(file, rendered)


def file_commit(file):
    return (
        subprocess.run(
            ["git", "log", "-1", "--format=%H", "HEAD", "--", file],
            check=False,
            capture_output=True,
        )
        .stdout.decode("utf-8")
        .strip()
    )


def version_tags():
    parts = stable.rust_version.split(".")
    tags = []
    for i in range(len(parts)):
        tags.append(".".join(parts[: i + 1]))
    return tags


def single_library(tags, architectures, dir):
    return f"""
Tags: {", ".join(tags)}
Architectures: {", ".join(architectures)}
GitCommit: {file_commit(os.path.join(dir, "Dockerfile"))}
Directory: {dir}
"""


def generate_stackbrew_library():
    commit = file_commit("x.py")

    library = f"""\
# this file is generated via https://github.com/rust-lang/docker-rust/blob/{commit}/x.py

Maintainers: Steven Fackler <sfackler@gmail.com> (@sfackler),
             Scott Schafer <schaferjscott@gmail.com> (@Muscraft),
             Jakub Beránek <berykubik@gmail.com> (@kobzol)
GitRepo: https://github.com/rust-lang/docker-rust.git
GitFetch: refs/heads/main
"""

    for release in debian_releases:
        tags = []
        for version_tag in version_tags():
            tags.append(f"{version_tag}-{release.name}")
        tags.append(release.name)
        if release.is_latest:
            tags.extend(version_tags())
            tags.append("latest")

        bashbrews = [a.bashbrew for a in release.arches]

        library += single_library(
            tags, bashbrews, os.path.join(stable.name, release.name)
        )

        tags = []
        for version_tag in version_tags():
            tags.append(f"{version_tag}-slim-{release.name}")
        tags.append(f"slim-{release.name}")
        if release.is_latest:
            for version_tag in version_tags():
                tags.append(f"{version_tag}-slim")
            tags.append("slim")

        library += single_library(
            tags, bashbrews, os.path.join(stable.name, release.name, "slim")
        )

    for release in ubuntu_releases:
        aliases = [f"ubuntu-{release.name}", f"ubuntu-{release.version}"]
        if release.is_latest:
            aliases.append("ubuntu")

        tags = []
        for alias in aliases:
            tags.extend(f"{version_tag}-{alias}" for version_tag in version_tags())
            tags.append(alias)

        bashbrews = [a.bashbrew for a in release.arches]

        library += single_library(
            tags, bashbrews, os.path.join(stable.name, "ubuntu", release.version)
        )
    for release in alpine_releases:
        tags = []
        for version_tag in version_tags():
            tags.append(f"{version_tag}-alpine{release.version}")
        tags.append(f"alpine{release.version}")
        if release.is_latest:
            for version_tag in version_tags():
                tags.append(f"{version_tag}-alpine")
            tags.append("alpine")

        library += single_library(
            tags,
            [a.bashbrew for a in alpine_arches],
            os.path.join(stable.name, f"alpine{release.version}"),
        )

    print(library)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    update_parser = subparsers.add_parser("update")
    update_parser.add_argument("--rust", metavar="VERSION", dest="rust", action="store")
    update_parser.add_argument(
        "--rustup", metavar="VERSION", dest="rustup", action="store"
    )

    generate_stackbrew_library_parser = subparsers.add_parser(
        "generate-stackbrew-library"
    )

    args = parser.parse_args()
    if args.subcommand == "update":
        if args.rust:
            rust_version = args.rust
            stable = Channel("stable", rust_version)
            supported_channels[0] = stable
            write_versions(rust_version, rustup_version)

        if args.rustup:
            rustup_version = args.rustup
            write_versions(rust_version, rustup_version)

        update_debian()
        update_alpine()
        update_ubuntu()
        update_ci()
        update_mirror_stable_ci()
        update_nightly_ci()
    elif args.subcommand == "generate-stackbrew-library":
        generate_stackbrew_library()
