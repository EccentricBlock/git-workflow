#!/usr/bin/env python3
"""Shared errors, validators, strict JSON and bounded process runner. Python 3.12+, Linux."""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import selectors
import signal
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "2.0.0"
# Forge CLIs run from here so that a checked-out repository cannot supply their configuration.
NEUTRAL_CWD = "/"
MAX_INPUT = 2 * 1024 * 1024
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
# SSH-over-443 endpoints that serve the same repositories as the API host.
SSH_HOST_ALIASES = {"ssh.github.com": "github.com", "altssh.gitlab.com": "gitlab.com"}


class GuardError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def require(test, code):
    if not test:
        raise GuardError(code)


def integer(value):
    require(type(value) is int and value > 0, "invalid_id")
    return value


def sha(value):
    require(isinstance(value, str) and SHA.fullmatch(value), "invalid_sha")
    return value


def clean_string(value):
    require(
        isinstance(value, str) and value and not any(ord(c) < 32 or ord(c) == 127 for c in value),
        "invalid_string",
    )
    return value


def host(value):
    clean_string(value)
    require(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[0-9]{1,5})?", value) is not None,
        "invalid_host",
    )
    hostname, _, port = value.partition(":")
    require(
        all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", x) for x in hostname.split(".")),
        "invalid_host",
    )
    require(not port or 1 <= int(port) <= 65535, "invalid_host")
    return value


def project_path(value):
    clean_string(value)
    parts = value.split("/")
    require(
        len(parts) >= 2
        and all(
            re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", x)
            and x not in (".", "..")
            and not x.endswith(".git")
            for x in parts
        ),
        "invalid_project_path",
    )
    return value


def branch(value):
    clean_string(value)
    require(
        not value.startswith(("-", "/")) and not value.endswith(("/", ".")) and value != "@",
        "invalid_branch",
    )
    require(
        not any(x in value for x in ("..", "@{", "//")) and not re.search(r"[ ~^:?*\[\\]", value),
        "invalid_branch",
    )
    require(
        all(not x.startswith(".") and not x.endswith(".lock") for x in value.split("/")),
        "invalid_branch",
    )
    return value


def parse_remote(value):
    """Restricted non-secret HTTPS, ssh:// or scp syntax; no helper/local/alias inference."""
    clean_string(value)
    if "://" in value:
        try:
            p = urlsplit(value)
            require(
                p.scheme in ("https", "ssh") and not p.query and not p.fragment and p.hostname,
                "unsupported_remote",
            )
            require(
                p.password is None and (p.scheme == "ssh" or p.username is None),
                "credential_remote",
            )
            require(p.scheme != "ssh" or p.username in (None, "git"), "unsupported_ssh_user")
            require(p.port is None or 1 <= p.port <= 65535, "invalid_remote_port")
            h = p.hostname.lower()
            if p.scheme == "ssh":
                h = SSH_HOST_ALIASES.get(h, h)  # The SSH port is transport, not the API port.
            if p.port and (p.scheme == "https" and p.port != 443):
                h += ":" + str(p.port)
            path = p.path.removeprefix("/")
        except ValueError:
            raise GuardError("invalid_remote") from None
    else:
        m = re.fullmatch(r"(?:git@)?([A-Za-z0-9.-]+):([^:]+)", value)
        require(m, "unsupported_remote")
        h, path = m.group(1).lower(), m.group(2)
        h = SSH_HOST_ALIASES.get(h, h)
    if path.endswith(".git"):
        path = path[:-4]
    return {"host": host(h), "project_path": project_path(path)}


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate_json_key")
        out[key] = value
    return out


def _json_float(raw):
    value = float(raw)
    require(math.isfinite(value), "invalid_json_number")
    return value


def _json_text(value):
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, dict):
        for key, item in value.items():
            _json_text(key)
            _json_text(item)
    elif isinstance(value, list):
        for item in value:
            _json_text(item)


def json_load(raw):
    require(isinstance(raw, (bytes, str)), "invalid_json")
    try:
        require(
            len(raw if isinstance(raw, bytes) else raw.encode("utf-8")) <= MAX_INPUT, "input_limit"
        )
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        value = json.loads(
            raw,
            object_pairs_hook=_pairs,
            parse_float=_json_float,
            parse_constant=lambda _: (_ for _ in ()).throw(GuardError("invalid_json_number")),
        )
        _json_text(value)
        return value
    except (ValueError, UnicodeError, RecursionError):
        raise GuardError("invalid_json") from None


def load_file(path):
    with open(path, "rb") as f:
        return json_load(f.read(MAX_INPUT + 1))


def utcnow():
    return dt.datetime.now(dt.UTC)


def timestamp(value):
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(stamp.tzinfo is not None, "invalid_timestamp")
        return stamp
    except (TypeError, AttributeError, ValueError):
        raise GuardError("invalid_timestamp") from None


def optional_sha(value):
    return None if value is None else sha(value)


def optional_timestamp(value):
    """None or the original timezone-aware ISO-8601 string."""
    if value is None:
        return None
    timestamp(value)
    return value


REDIRECT_ENV = {
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_REPLACE_REF_BASE",
    "GIT_CONFIG",
    "GIT_CONFIG_COUNT",
    "GIT_CONFIG_PARAMETERS",
}


def reject_git_overrides():
    require(
        not any(k in os.environ for k in REDIRECT_ENV)
        and not any(k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")) for k in os.environ),
        "git_environment_override",
    )


# Each forge CLI receives only its own tokens; Git, hooks, checks and helpers receive none.
FORGE_TOKEN_ENV = {
    "gh": ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"),
    "glab": ("GITLAB_TOKEN", "GITLAB_ACCESS_TOKEN", "OAUTH_TOKEN", "CI_JOB_TOKEN", "JOB_TOKEN"),
}
TOKEN_ENV = tuple(key for keys in FORGE_TOKEN_ENV.values() for key in keys)
# Variables that would redirect a forge CLI away from the explicit host, or log request data.
FORGE_REDIRECT_ENV = (
    "GH_HOST",
    "GH_REPO",
    "GH_DEBUG",
    "GH_FORCE_TTY",
    "DEBUG",
    "GITLAB_HOST",
    "GITLAB_URI",
    "GL_HOST",
    "GITLAB_REPO",
    "GITLAB_API_HOST",
    "GITLAB_SUBFOLDER",
    "GLAB_API_PROTOCOL",
    "API_PROTOCOL",
    "GLAB_SKIP_TLS_VERIFY",
    "SKIP_TLS_VERIFY",
)


def process_environment(base=None):
    """The effective child environment; explicit bases never inherit host values."""
    env = dict(os.environ if base is None else base)
    for key in list(env):
        if key.startswith(("GIT_TRACE", "GLAB_DEBUG")):
            del env[key]
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0",
            "GH_PROMPT_DISABLED": "1",
            "GH_NO_UPDATE_NOTIFIER": "1",
            "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
            "GH_PAGER": "cat",
            "GLAB_CHECK_UPDATE": "false",
            "GLAB_NO_PROMPT": "1",
            "NO_COLOR": "1",
            "GIT_PAGER": "cat",
            "PAGER": "cat",
            "LC_ALL": "C",
        }
    )
    return env


def names_host(value, hostname):
    """Whether a `GITLAB_HOST`-style value (bare host or URL) names exactly this host."""
    if not value:
        return False
    try:
        parsed = urlsplit(value if "://" in value else "https://" + value)
        return parsed.scheme == "https" and parsed.netloc.lower() == hostname
    except ValueError:
        return False


def run(
    argv,
    cwd,
    timeout=30,
    limit=65536,
    allowed_codes=(0,),
    *,
    return_status=False,
    environment=None,
    forge_host=None,
):
    """Drain both pipes with a shared byte budget; suppress raw failures and kill process group."""
    require(
        type(timeout) in (int, float)
        and 0 < timeout <= 120
        and type(limit) is int
        and 0 < limit <= MAX_INPUT,
        "invalid_process_limits",
    )
    env = process_environment(environment)
    program = Path(str(argv[0])).name if argv else ""
    for name, keys in FORGE_TOKEN_ENV.items():
        if name != program:
            for key in keys:
                env.pop(key, None)
    if program in FORGE_TOKEN_ENV:
        named = [env.get(k) for k in ("GITLAB_HOST", "GITLAB_URI", "GL_HOST")]
        for key in FORGE_REDIRECT_ENV:
            env.pop(key, None)
        # glab sends an environment token only to configured hosts and the one GITLAB_HOST
        # names, so keep that naming when it agrees with the explicit target.
        if program == "glab" and forge_host and any(names_host(v, forge_host) for v in named):
            env["GITLAB_HOST"] = forge_host
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except FileNotFoundError:
        raise GuardError("executable_or_cwd_missing") from None
    out = bytearray()
    total = 0
    start = time.monotonic()
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ, True)
            sel.register(proc.stderr, selectors.EVENT_READ, False)
            while sel.get_map():
                remaining = timeout - (time.monotonic() - start)
                require(remaining > 0, "process_timeout")
                for key, _ in sel.select(min(remaining, 0.1)):
                    data = os.read(key.fileobj.fileno(), min(65536, limit - total + 1))
                    if not data:
                        sel.unregister(key.fileobj)
                        continue
                    total += len(data)
                    require(total <= limit, "output_limit")
                    if key.data:
                        out.extend(data)
            # Wait for exit without reaping: the unreaped child keeps its PID and process group
            # reserved, so the kill below can never reach a recycled PID.
            while not _exited(proc.pid):
                require(time.monotonic() - start < timeout, "process_timeout")
                time.sleep(0.01)
    finally:
        # Stop descendants left holding resources, then reap the child.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        proc.stdout.close()
        proc.stderr.close()
    require(proc.returncode in allowed_codes, "command_failed")
    return (bytes(out), proc.returncode) if return_status else bytes(out)


def _exited(pid):
    """True once the child has exited; it stays unreaped (a zombie) until `wait`."""
    info = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
    return info is not None and info.si_pid == pid


def as_text(data):
    try:
        return data.decode("utf-8").rstrip("\n")
    except UnicodeError:
        raise GuardError("invalid_utf8") from None
