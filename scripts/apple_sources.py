#!/usr/bin/env python3
"""Prepare the Apple driver's versioned dist/ trees with the shared pin and patch rules."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import patches


def apple_pins():
    components = json.loads(patches.VERSIONS_PATH.read_text(encoding="utf-8"))["components"]
    return {name: patches.component_pins(name, "apple") for name, entry in components.items()
            if "apple" in entry["platforms"]}


def checkout_matches(directory, commit):
    if not (directory / ".git").is_dir():
        return False
    result = subprocess.run(["git", "-C", str(directory), "rev-parse", "HEAD"],
                            capture_output=True, text=True)
    return result.returncode == 0 and result.stdout.strip() == commit


def cache_digest(directory, patch_files, prebuilt):
    # The commit identifies the original tree, not the working files. Include
    # patch additions and deletions but ignore untracked build products.
    if prebuilt or not (directory / ".git").is_dir():
        paths = {p.relative_to(directory) for p in directory.rglob("*")
                 if p.is_symlink() or p.is_file()}
    else:
        tree = subprocess.check_output(["git", "-C", directory, "ls-tree", "-rz", "HEAD"])
        paths = {Path(os.fsdecode(row.split(b"\t", 1)[1])) for row in tree.split(b"\0")
                 if row and not row.startswith(b"160000 ")}  # no submodules in the build
    if patch_files:
        stats = subprocess.check_output(["git", "apply", "--numstat", "-z", *patch_files])
        paths.update(Path(os.fsdecode(row.split(b"\t", 2)[2])) for row in stats.split(b"\0") if row)
    digest = hashlib.sha256()
    for name in sorted(paths):
        path = directory / name
        if path.is_symlink():
            value = "link:" + os.readlink(path)
        elif path.is_file():
            value = f"{path.stat().st_mode & 0o111:o}:" + patches.sha256_file(path)
        else:
            value = "absent"
        digest.update(os.fsencode(name) + b"\0" + os.fsencode(value) + b"\0")
    return digest.hexdigest()


def install_tree(ready, destination):
    """Publish a complete tree in one rename, retaining the old one in the temporary directory."""
    if not destination.exists():
        ready.rename(destination)
        return
    # POSIX rename cannot replace a nonempty directory. macOS and the Linux
    # CI host both support exchanging two names on the same filesystem.
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rc = libc.renamex_np(os.fsencode(ready), os.fsencode(destination), 2)  # RENAME_SWAP
    else:
        # AT_FDCWD, absolute or cwd-relative paths, RENAME_EXCHANGE.
        rc = libc.renameat2(-100, os.fsencode(ready), -100, os.fsencode(destination), 2)
    if rc:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def restore(library, frameworks, slices):
    """Restore the self-built thin ZIPs that match this checkout, or request a source build."""
    import keys

    root = Path.cwd()
    group = keys.GROUPS["apple"]
    if library not in group.self_built:
        patches.fail(f"unknown self-built Apple library: {library}")
    key = keys.library_key(root, group, library)
    section = keys.group_section(keys.load_manifest(root), group)
    entry = section["libraries"].get(library)
    if keys.entry_problems(entry, key, library, group) or not frameworks.issubset(entry["frameworks"]):
        return False

    requested = {}
    for spec in slices:
        platform, _, archs = spec.partition("=")
        archs = archs.split(",")
        if platform not in group.platforms or not set(archs) <= set(keys.APPLE_ARCHES[platform]):
            patches.fail(f"invalid Apple slice: {spec}")
        if not isinstance(entry["prebuilt"][platform], dict):
            return False  # legacy bare name, no authenticated digest
        requested[platform] = archs

    dist = root / "dist"
    cache = dist / f"{library}-prebuilt-{key}"
    cache.mkdir(parents=True, exist_ok=True)
    # Keep only verified ZIPs in the cache. Always reconstruct the thin tree
    # from them, so neither a partial extraction nor an old slice can survive.
    with tempfile.TemporaryDirectory(dir=dist) as tmp:
        ready = Path(tmp) / "ready"
        for platform, archs in requested.items():
            record = entry["prebuilt"][platform]
            archive = cache / record["asset"]
            if not archive.is_file() or patches.sha256_file(archive) != record["checksum"]:
                download = Path(tmp) / "download"
                url = keys.asset_location(section, record) + "/" + archive.name
                subprocess.run(["wget", "-O", str(download), url], check=True)
                if patches.sha256_file(download) != record["checksum"]:
                    patches.fail(f"{archive.name}: thin ZIP checksum mismatch")
                download.replace(archive)
            actual = keys.validate_apple_thin(archive, library, platform)
            if not frameworks.issubset(actual):
                patches.fail(f"{archive.name}: missing required frameworks {sorted(frameworks - actual)}")
            extracted = Path(tmp) / platform
            subprocess.run(["/usr/bin/unzip", "-qo", str(archive), "-d", str(extracted)], check=True)
            include = extracted / "include"
            for arch in archs:
                src = extracted / "lib" / platform / "thin" / arch / "lib"
                config = extracted / "pkgconfig-example" / platform / arch
                target = ready / platform / "thin" / arch
                shutil.copytree(src, target / "lib")
                shutil.copytree(include, target / "include")
                pc = target / "lib/pkgconfig"
                shutil.copytree(config, pc)
                for path in pc.rglob("*.pc"):
                    path.write_bytes(path.read_bytes().replace(b"/path/to/workdir", os.fsencode(dist)))
        install_tree(ready, dist / library)
    return True


def prepare(library, prebuilt):
    component = patches.canonical_component(library)
    pin = apple_pins()[component]
    kind = pin["kind"]
    supported = {"prebuilt"} if prebuilt else {"git", "archive"}
    if kind not in supported:
        patches.fail(f"{library}: the Apple build driver cannot use a {kind} pin here")
    if prebuilt and not pin.get("sha256"):
        patches.fail(f"{library}: missing archive checksum")
    name = f"{library}-{pin['version']}"
    if Path(name).name != name:
        patches.fail(f"invalid Apple build directory {name!r}")
    directory = Path("dist") / name
    state_file = directory.with_name(name + ".patch-state")
    state = {key: pin.get(key) for key in ("kind", "version", "url", "ref", "commit", "sha256")}
    pool = Path("patches") / component / "pool"
    patch_files = [pool / name for name in patches.resolve(component, "apple")]
    state["patches"] = [[p.name, patches.sha256_file(p)] for p in patch_files]
    if directory.is_dir() and state_file.is_file():
        try:
            saved = json.loads(state_file.read_text())
        except (ValueError, OSError):
            saved = None
        if (isinstance(saved, dict) and saved.get("inputs") == state
                and (kind != "git" or checkout_matches(directory, pin["commit"]))
                and saved.get("digest") == cache_digest(directory, patch_files, prebuilt)):
            return

    # Fetch and verify before replacing a prior checkout. A failed patch or
    # interrupted download must never make a later build reuse a partial tree.
    directory.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        source = Path(tmp) / "source"
        if prebuilt:
            archive = Path(tmp) / "library.zip"
            subprocess.run(["wget", "-O", str(archive), pin["url"]], check=True)
            if patches.sha256_file(archive) != pin["sha256"]:
                patches.fail(f"{library}: downloaded archive does not match versions.json")
            subprocess.run(["/usr/bin/unzip", "-qo", str(archive), "-d", str(source)], check=True)
        else:
            patches.cmd_fetch(component, "apple", str(source))
        expected = json.dumps({"inputs": state, "digest": cache_digest(source, patch_files, prebuilt)},
                              sort_keys=True)
        install_tree(source, directory)
        state_file.write_text(expected)


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parents[1])
    if sys.argv[1:] == ["pins"]:
        print(json.dumps({name: {key: pin.get(key) for key in ("version", "commit")}
                          for name, pin in apple_pins().items()}))
    elif len(sys.argv) >= 5 and sys.argv[1] == "restore":
        print("restored" if restore(sys.argv[2], set(sys.argv[3].split(",")), sys.argv[4:]) else "build")
    elif len(sys.argv) == 3 and sys.argv[1] in ("source", "prebuilt"):
        prepare(sys.argv[2], sys.argv[1] == "prebuilt")
    else:
        patches.fail("usage: apple_sources.py pins | (source|prebuilt) <library> | restore <library> <frameworks> <platform=archs>...")
