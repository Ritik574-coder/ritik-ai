"""Start local media decoders in a separate, least-privilege Linux process."""

import errno
import json
import importlib.util
import os
from pathlib import Path
import shutil
import sys

# Only this environment reaches the decoder. No API keys, agent sockets or
# inherited dynamic-loader configuration. No process-wide changes in the server.
ENV = {
    "LANG": "C.UTF-8",
    "PATH": "/usr/bin:/bin",
    "HOME": "/nonexistent",
    "OPENBLAS_NUM_THREADS": "1",
}


def policy():
    return (
        "compatibility"
        if os.getenv("STUDIO_MEDIA_POLICY") == "compatibility"
        else "restricted"
    )


def launch(cmd, output=None, subtitles=None):
    cmd = [str(a) for a in cmd]
    if cmd[0] != "@image":
        program = shutil.which(cmd[0])
        if not program:
            raise FileNotFoundError(cmd[0])
        cmd[0] = str(Path(program).resolve())
    inputs = [
        str(Path(cmd[i + 1]).absolute())
        for i, word in enumerate(cmd[:-1])
        if word == "-i" and cmd[i + 1] != "-"
    ]
    if subtitles is not None:
        inputs.append(str(Path(subtitles).absolute()))
    config = dict(
        inputs=inputs,
        output=str(Path(output).absolute()) if output else None,
        mode=policy(),
    )
    if cmd[0] == "@image":
        spec = importlib.util.find_spec("PIL")
        if not spec or not spec.origin:
            raise FileNotFoundError("Install Pillow to import images.")
        config["imaging"] = str(Path(spec.origin).resolve().parent.parent)
    return dict(
        args=[
            sys.executable,
            "-I",
            "-B",
            "-S",
            str(Path(__file__).resolve()),
            json.dumps(config),
            *cmd,
        ],
        env=ENV,
    )


def limits():
    import resource

    for kind, value in (
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NOFILE, 192),
        (resource.RLIMIT_AS, 1536 * 1024 * 1024),
        (resource.RLIMIT_FSIZE, 102 * 1024 * 1024),
        (resource.RLIMIT_CPU, 660),
    ):
        _, hard = resource.getrlimit(kind)
        ceiling = min(value, hard) if hard != resource.RLIM_INFINITY else value
        resource.setrlimit(kind, (ceiling, ceiling))


def restrict(inputs, output, program):
    import ctypes as c

    if sys.platform != "linux" or os.uname().machine not in ("x86_64", "aarch64"):
        raise OSError("Unsupported media isolation platform")
    libc = c.CDLL(None, use_errno=True)
    sec = c.CDLL("libseccomp.so.2")
    # Linux UAPI landlock.h, ABI 3 adds TRUNCATE. No ambient write access.
    create, add, enforce = 444, 445, 446
    if libc.syscall(create, 0, 0, 1) < 3 or libc.prctl(38, 1, 0, 0, 0):
        raise OSError("Landlock ABI 3 or later is required")
    rights = c.c_uint64((1 << 15) - 1)
    rules = libc.syscall(create, c.byref(rights), c.sizeof(rights), 0)
    if rules < 0:
        raise OSError(c.get_errno(), "Cannot create rules")

    class Beneath(c.Structure):
        _pack_ = 1
        _fields_ = [("access", c.c_uint64), ("fd", c.c_int)]

    execute, write, read, listing, regular, truncate = 1, 2, 4, 8, 1 << 8, 1 << 14

    def allow(path, mask, optional=False):
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except FileNotFoundError:
            if optional:
                return
            raise
        try:
            entry = Beneath(mask, fd)
            if libc.syscall(add, rules, 1, c.byref(entry), 0):
                raise OSError(c.get_errno(), "Cannot add path")
        finally:
            os.close(fd)

    try:
        for path in (
            "/usr/lib",
            "/lib",
            "/lib64",
            "/usr/local/lib",
            "/usr/share/fonts",
            "/etc/fonts",
            "/usr/share/fontconfig",
            "/var/cache/fontconfig",
            "/usr/share/poppler",
            "/usr/share/zoneinfo",
        ):
            allow(path, read | listing, True)
        for path in ("/etc/ld.so.cache", "/etc/localtime", "/dev/urandom", "/dev/null"):
            allow(path, read, True)
        for loader in ("/lib64/ld-linux-x86-64.so.2", "/lib/ld-linux-aarch64.so.1"):
            allow(loader, read | execute, True)
        if program:
            allow(program, read | execute)
        for path in inputs:
            if Path(path).is_symlink() or not Path(path).is_file():
                raise OSError("Expected a regular input")
            allow(path, read)
        if output:
            allow(output, read | write | listing | regular | truncate)
        if libc.syscall(enforce, rules, 0):
            raise OSError(c.get_errno(), "Cannot enforce paths")
    finally:
        os.close(rules)

    # libseccomp filters apply to the child and its threads after exec.
    sec.seccomp_init.restype = c.c_void_p
    ctx = c.c_void_p(sec.seccomp_init(0x7FFF0000))
    if not ctx.value:
        raise OSError("Cannot initialize seccomp")
    try:
        denied = """socket socketpair connect accept accept4 bind listen sendto sendmsg sendmmsg
        ptrace process_vm_readv process_vm_writev pidfd_getfd pidfd_send_signal kill tkill
        mount umount2 pivot_root chroot unshare setns bpf kexec_load perf_event_open
        io_uring_setup io_uring_enter io_uring_register keyctl add_key request_key
        chmod fchmod fchmodat fchmodat2 chown fchown lchown fchownat utime utimes utimensat
        setxattr lsetxattr fsetxattr removexattr lremovexattr fremovexattr
        fork vfork""".split()
        for name in denied:
            nr = sec.seccomp_syscall_resolve_name(name.encode())
            if nr >= 0 and sec.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, nr, 0):
                raise OSError("Cannot install syscall filter")
        if sec.seccomp_load(ctx):
            raise OSError("Cannot enforce syscall filter")
    finally:
        sec.seccomp_release(ctx)


def image():
    import io
    from PIL import Image, ImageOps

    with Image.open(
        io.BytesIO(sys.stdin.buffer.read(100_000_001)), formats=("JPEG", "PNG")
    ) as im:
        if im.width * im.height > 24_000_000:
            raise ValueError
        im = ImageOps.exif_transpose(im)
        im.thumbnail((1920, 1920))
        # Pillow streams the re-encoded pixels to a parent-owned descriptor.
        im.convert("RGB").save(sys.stdout.buffer, "JPEG", quality=94)


def main():
    config = json.loads(sys.argv[1])
    cmd = sys.argv[2:]
    picture = cmd[0] == "@image"
    limits()
    if picture:
        sys.path.insert(0, config["imaging"])
        # Load codecs before applying the allowlist. No input is read yet.
        from PIL import Image, ImageOps  # noqa: F401

        Image.preinit()
    if config["mode"] == "restricted":
        restrict(config["inputs"], config["output"], None if picture else cmd[0])
    if picture:
        image()
    else:
        os.execve(cmd[0], cmd, ENV)


if __name__ == "__main__":
    main()
