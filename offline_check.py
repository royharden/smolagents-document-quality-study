"""Linux-only, fail-closed process boundary; never run dependency provisioning here."""
import argparse
import ctypes
import errno
import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PIN = "6ab1cce96ef106504434345f741d13c4c2caab14"
ORIGIN = "https://github.com/huggingface/smolagents.git"


def boundary():
    # Existing descriptors test connect/bind independently of socket denial.
    outgoing = socket.socket()
    listener = socket.socket()
    lib = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    context = lib.seccomp_init(0x7FFF0000)  # SCMP_ACT_ALLOW
    if not context:
        raise RuntimeError("seccomp_init failed")
    try:
        for name in ("socket", "socketpair", "connect", "bind", "listen", "sendto", "sendmsg", "sendmmsg"):
            number = lib.seccomp_syscall_resolve_name(name.encode())
            if number < 0 or lib.seccomp_rule_add(context, 0x00050000 | errno.EPERM, number, 0):
                raise RuntimeError(f"Cannot deny {name}")
        if lib.seccomp_load(context):
            raise RuntimeError("seccomp_load failed")
    finally:
        lib.seccomp_release(context)
    for label, attempt in (
        ("outbound connect", lambda: outgoing.connect(("192.0.2.1", 443))),
        ("listener bind", lambda: listener.bind(("127.0.0.1", 0))),
        ("new socket", socket.socket),
    ):
        try:
            attempt()
        except OSError as error:
            if error.errno != errno.EPERM:
                raise
            print(f"BOUNDARY: {label} rejected with EPERM", flush=True)
        else:
            raise RuntimeError(f"Boundary failed: {label}")
    outgoing.close()
    listener.close()


def verify_checkout(upstream):
    command = ["git", "--no-optional-locks", "-c", "core.autocrlf=true", "-C", str(upstream)]
    def git_output(*args):
        return subprocess.check_output([*command, *args], text=True)

    if git_output("rev-parse", "HEAD").strip() != PIN:
        raise RuntimeError("Wrong smolagents checkout revision")
    if git_output("config", "--local", "--get", "remote.origin.url").strip() != ORIGIN:
        raise RuntimeError("Wrong smolagents checkout origin")
    subprocess.run([*command, "diff", "--quiet", "--no-ext-diff", "--no-textconv",
                    PIN, "--", "src/smolagents", "pyproject.toml", "LICENSE"], check=True)

    tracked = set(git_output("ls-tree", "-r", "--name-only", "-z",
                             PIN, "--", "src/smolagents").rstrip("\0").split("\0"))
    package = upstream / "src/smolagents"
    files = {path.relative_to(upstream).as_posix() for path in package.rglob("*") if path.is_file()}
    if files != tracked or any(path.is_symlink() for path in package.rglob("*")):
        raise RuntimeError("The smolagents source file set differs from the pinned Git tree")
    return upstream / "src"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "test", "mutation"))
    parser.add_argument("--upstream", type=Path, required=True,
                        help="Upstream Git checkout at the pinned commit")
    parser.add_argument("--dependencies", type=Path, required=True,
                        help="Directory with the preinstalled locked dependencies")
    args = parser.parse_args()
    if not sys.flags.isolated or not sys.flags.no_site:
        parser.error("Start Python with -I -S")
    upstream = args.upstream.resolve(strict=True)
    dependencies = args.dependencies.resolve(strict=True)
    if not dependencies.is_dir():
        parser.error("--dependencies must name a directory")
    with tempfile.TemporaryDirectory(prefix="isolated-", dir=ROOT) as scratch:
        os.environ.clear()
        os.environ.update({
            "PATH": str(Path(sys.executable).parent) + ":/usr/bin:/bin",
            "HOME": scratch, "USERPROFILE": scratch,
            "XDG_CONFIG_HOME": scratch, "XDG_CACHE_HOME": scratch,
            "HF_HOME": scratch, "HF_HUB_CACHE": scratch,
            "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
            "DO_NOT_TRACK": "1", "OTEL_SDK_DISABLED": "true",
            "PYTHON_DOTENV_DISABLED": "1",
            "OTEL_TRACES_EXPORTER": "none", "OTEL_METRICS_EXPORTER": "none",
            "OTEL_LOGS_EXPORTER": "none", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": scratch,
        })
        os.chdir(scratch)
        sys.dont_write_bytecode = True
        boundary()
        source_path = verify_checkout(upstream)
        # -S leaves dependency startup hooks inactive.
        sys.path[:0] = [str(source_path), str(dependencies)]
        spec = importlib.util.find_spec("smolagents")
        if spec is None or Path(spec.origin).resolve() != source_path / "smolagents/__init__.py":
            raise RuntimeError("Package does not resolve to the pinned checkout")
        for package in ("opentelemetry", "openinference", "arize", "phoenix", "e2b", "dotenv"):
            if package != "dotenv" and importlib.util.find_spec(package) is not None:
                raise RuntimeError(f"Unexpected optional integration: {package}")
        print(f"ORIGIN: verified smolagents checkout {PIN}", flush=True)
        from smolagents.tools import Tool

        if args.mode == "preflight":
            class ContractProbe(Tool):
                name = "document_quality"
                description = "Synthetic text contract probe"
                inputs = {"text": {"type": "string", "description": "Synthetic text"}}
                output_type = "string"

                def forward(self, text: str) -> str:
                    return text

            probe = ContractProbe()
            assert probe(text="a\n\nb") == probe({"text": "a\n\nb"}) == "a\n\nb"
            print("PREFLIGHT: pinned constructor and both dispatch paths passed")
            return 0
        sys.path.insert(0, str(ROOT))
        import pytest
        mutant = args.mode == "mutation"
        if mutant:
            source = (ROOT / "document_quality.py").read_text()
            original = "sum(bool(line.strip()) for line in text.splitlines())"
            assert source.count(original) == 1
            (Path(scratch) / "document_quality.py").write_text(source.replace(original, "len(text.splitlines())"))
            sys.path.insert(0, scratch)
            import document_quality
            assert Path(document_quality.__file__).parent == Path(scratch)
        result = pytest.main([str(ROOT / "test_document_quality.py"), "-q", "-p", "no:cacheprovider"])
        if mutant:
            if result != pytest.ExitCode.TESTS_FAILED:
                raise RuntimeError(f"Mutant was not killed by assertion failures: {result}")
            print("MUTATION: all-lines mutant killed by contract assertions")
            return 0
        return result


if __name__ == "__main__":
    raise SystemExit(main())
