"""Shared LLM backend registry for adr-kit's model-calling entry points.

ADR-017 replaced a pinned vendor CLI with a named enum resolving to a code-side
command table. `bin/adr-judge` shipped that table under TASK-59; `bin/adr-suggest`
kept its own default command vector naming one vendor and one pinned model tag,
and kept honouring `suggest.llm_cmd` / `judge.llm_cmd` (TASK-72), so the
guarantee "repository-tracked configuration may never introduce a command" held
for one entry point and not the other.

This module is that table, extracted so there is exactly one of it. A second
registry that drifts from the first is worse than the single violation it would
have replaced: it puts the rule in two places and lets them disagree silently.

Both importers reach it through their own `_load_sibling`, so no sys.path entry
is created and nothing committed next to these scripts can shadow it.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Tuple

# Which entry point is running, used only as the warning prefix. A plain module
# global rather than a parameter threaded through three factories and four
# backend classes: exactly one entry point runs per process, so there is no
# second value for it to be wrong about. Importers assign it at load time.
TOOL = "adr-kit"

# ---------- backend registry (ADR-017) ----------
#
# The judge used to hard-code one vendor CLI and one pinned model tag. Two
# things were wrong with that shape. A user working in a different agent got a
# judge that did not match the assistant they were actually using, and the
# pinned tag was a vendor decision adr-kit had no standing to make on their
# behalf. ADR-017 replaces it with a named enum resolving to THIS table.
#
# The registry is code-side on purpose. .adr-kit.json is committed, so anyone
# with commit access authors it; it may select among backends the operator has
# enabled, but it may never introduce a binary, an endpoint, or a credential.
# Because the table lives here and config carries only an enum value, that
# property is structural rather than guarded: there is no argument vector in
# any configuration file, tracked or not, for a check to have to refuse.

BACKEND_HOST = "host"
BACKEND_NAMES = (BACKEND_HOST,)
DEFAULT_BACKEND = BACKEND_HOST

# Non-interactive entry point of each certified client (ADR-010), verified
# 2026-07-30 against the installed binaries: claude 2.1.220, codex-cli 0.145.0,
# GitHub Copilot CLI 1.0.71. Deliberately NO model flag in any row -- each CLI
# then resolves whatever model its own user configured, which is the entire
# point of the host backend.
#
# OpenCode (1.18.28, verified 2026-10-06) reads the prompt on stdin and writes
# the answer to stdout. `--pure` skips external plugins: run inside a project
# with adr-kit's own OpenCode plugin, a judging call would otherwise trigger
# that plugin's hooks. It is a host here, not a certified client (ADR-039).
#
# OMP (18.12.5, verified 2026-10-21) reads the prompt on stdin in print mode
# and writes only the answer to stdout. `--no-extensions` keeps adr-kit's own
# OMP extension from firing inside a judging call, `--no-session` keeps the
# call out of the user's session list, and `--no-tools` keeps the judge a pure
# text answer. ADR-050 makes OMP a certified client once its native
# record passes.
HOST_COMMANDS = {
    "claude-code-cli": ["claude", "-p"],
    "codex-cli": ["codex", "exec"],
    "github-copilot-cli": ["copilot", "-p"],
    "opencode-cli": ["opencode", "run", "--pure"],
    "omp-cli": ["omp", "-p", "--no-extensions", "--no-session", "--no-tools"],
    "pi-cli": ["pi", "-p", "--no-extensions", "--no-session", "--no-tools"],
    "hermes-cli": ["hermes", "chat", "--query-file", "-", "--oneshot", "--quiet"],
}

# Machine-local, gitignored sibling of .adr-kit.json. Neither entry point can
# detect which client it runs in -- a `git commit` is client-agnostic, it
# happens whether or not any agent is running -- so the installer records the
# client here at install time, when it is known with certainty because the
# operator named it. ADR-017 rejects probing PATH: on a machine with all three
# CLIs installed the probe order would silently decide which vendor receives
# the repository diff, and that is a privacy decision made by accident.
LOCAL_CONFIG_NAME = ".adr-kit.local.json"

# Config keys that would carry a credential. docs/adr/.adr-kit.json is
# committed, so a key written there is a published key. The schema already
# refuses unknown properties, but "unknown property" does not tell an author
# what to do instead, and a leaked credential is worth an error that names the
# environment variable by hand.
# Anchored on the WHOLE key, not a substring: `inject.max_tokens` is a real
# setting and a substring match on "token" would refuse a valid config with a
# security error, which is the most expensive kind of false positive there is.
# Hence `_token` but not `_tokens`.
_CREDENTIAL_KEY_RE = re.compile(
    r"(?i)^(.*_)?(api_?key|key|secrets?|token|password|passwd|credentials?"
    r"|bearer|authorization)$"
)

def _warn(message: str) -> None:
    print(f"[{TOOL}] WARN: {message}", file=sys.stderr)


def _split_cmd(cmd_str: str) -> List[str]:
    """Split a shell command string into a token list, Windows-path-safe.

    shlex.split uses POSIX mode by default, which treats backslashes as escape
    characters. On Windows this mangles paths like C:\\Users\\... -> C:Users...
    before shutil.which ever sees them. Using posix=False preserves backslashes;
    we strip surrounding quote pairs that posix=False would otherwise keep.
    """
    tokens = shlex.split(cmd_str, posix=(sys.platform != "win32"))
    if sys.platform == "win32":
        stripped = []
        for t in tokens:
            if len(t) >= 2 and ((t[0] == '"' and t[-1] == '"') or (t[0] == "'" and t[-1] == "'")):
                t = t[1:-1]
            stripped.append(t)
        return stripped
    return tokens


class LLMBackend:
    """One way of getting a verdict out of a model.

    Three failure taxonomies live behind this interface -- process spawn, HTTP
    status, and daemon availability -- and ADR-017 requires all three to map to
    the same outcome: degrade to declarative-only, never block. So `judge`
    returns None for every fault rather than raising, and `unavailable_reason`
    reports what can be known before spending anything.
    """

    kind = ""

    def describe(self) -> str:
        raise NotImplementedError

    def unavailable_reason(self) -> Optional[str]:
        """Why this backend cannot run, checked before the first call."""
        return None

    def judge(self, prompt: str, timeout_s: int, adr_id: str) -> Optional[str]:
        """Return the model's raw response text, or None to degrade.

        `adr_id` labels the call in warnings. adr-judge passes the ADR under
        review; adr-suggest has no ADR yet and passes its own label.
        """
        raise NotImplementedError


def _kill_tree(proc: "subprocess.Popen[bytes]") -> None:
    """Stop `proc` and everything it started, as far as the platform allows.

    POSIX: the CLI runs in its own session, so its process group is the tree.
    Windows: `taskkill /T` walks the tree from the live parent. A grandchild
    whose parent has already exited is outside that tree and survives; the
    caller still returns on time, because nothing waits on its pipes.
    """
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def run_cli(cmd: List[str], input_text: str, timeout_s: float) -> subprocess.CompletedProcess:
    """Run a host CLI with a wall-clock bound that its children cannot defeat.

    `subprocess.run(capture_output=True, timeout=N)` kills only the direct
    child and then waits for EOF on the pipes, so a grandchild that inherited
    stdout held the call open until it exited: measured at 60 s for a 2 s
    timeout (TASK-210). Output therefore goes to temporary files, which nobody
    waits on, and a timeout takes the whole process tree down. Raises
    `subprocess.TimeoutExpired` on timeout, like `subprocess.run`.
    """
    session = {"start_new_session": True} if os.name != "nt" else {}
    # Resolve the name the way a shell would. On Windows an npm-installed CLI
    # (codex, copilot, opencode) is a `<name>.cmd` shim that CreateProcess only
    # finds by its full path, so the bare name failed with FileNotFoundError and
    # the LLM pass degraded silently (TASK-233).
    resolved = shutil.which(cmd[0]) if cmd else None
    if resolved:
        cmd = [resolved, *cmd[1:]]
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=out, stderr=err, **session
        )
        try:
            proc.communicate(input=input_text.encode("utf-8"), timeout=timeout_s)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            raise
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(
            cmd,
            proc.returncode,
            out.read().decode("utf-8", errors="replace"),
            err.read().decode("utf-8", errors="replace"),
        )


class SubprocessBackend(LLMBackend):
    """Spawn a client CLI, feed it the prompt on stdin, read stdout.

    Backs both the `host` backend and the operator overrides (--llm-cmd,
    ADR_KIT_LLM_CMD), because those differ in where the vector came from, not
    in how it is run.
    """

    kind = BACKEND_HOST

    def __init__(self, cmd: List[str], source: str, client: Optional[str] = None):
        self.cmd = list(cmd)
        self.source = source
        self.client = client

    def describe(self) -> str:
        label = self.client or "operator override"
        return f"{self.kind} ({label}): {' '.join(self.cmd)}"

    def unavailable_reason(self) -> Optional[str]:
        if not self.cmd:
            return "no host command was resolved"
        if shutil.which(self.cmd[0]) is None:
            return (
                f"{self.cmd[0]!r} is not on PATH; install the client CLI or "
                f"choose another judge.backend"
            )
        return None

    def judge(self, prompt: str, timeout_s: int, adr_id: str) -> Optional[str]:
        try:
            result = run_cli(self.cmd, prompt, timeout_s)
        except subprocess.TimeoutExpired:
            _warn(
                f"LLM call timed out after {timeout_s}s on {adr_id}; skipping "
                f"LLM pass. Increase judge.llm_timeout_seconds in .adr-kit.json "
                f"if commits routinely exceed this."
            )
            return None
        except OSError as e:
            # A command that cannot be spawned at all (CreateProcess/execvp
            # failure) must degrade like every other tooling fault, not escape
            # as an uncaught exception and exit 1 -- that would read as
            # "violation".
            _warn(
                f"LLM command could not be started "
                f"({e.__class__.__name__}); skipping LLM pass."
            )
            return None
        if result.returncode != 0:
            # SEC-LOW: don't leak stderr (may contain tokens, paths, prompts)
            # by default. Operators opt in to the full payload via ADR_KIT_DEBUG.
            if os.environ.get("ADR_KIT_DEBUG"):
                _warn(
                    f"LLM command exited {result.returncode} on {adr_id}: "
                    f"{result.stderr.strip()[:200]!r}; skipping LLM pass."
                )
            else:
                _warn("LLM call failed. Rerun with ADR_KIT_DEBUG=1 for details.")
            return None
        return result.stdout


def _host_backend(
    judge_cfg: Dict, local_cfg: Dict, warnings: List[str]
) -> Optional[SubprocessBackend]:
    """Build the host backend from the installer-written client id.

    Returns None when no client was recorded. ADR-017: "If no host command was
    written (adr-kit used outside a client install), the judge degrades to
    declarative-only with one warning. It does not guess."
    """
    client = (local_cfg.get("judge") or {}).get("host_client")
    if not client:
        warnings.append(
            f"judge.backend is 'host' but no client was recorded in "
            f"{LOCAL_CONFIG_NAME}; the LLM pass will not run. Register one with "
            f"`adr-judge --set-backend host --host-client "
            f"<{'|'.join(HOST_COMMANDS)}>` or via /adr-kit:init."
        )
        return None
    if client not in HOST_COMMANDS:
        warnings.append(
            f"{LOCAL_CONFIG_NAME} names unknown host client {client!r}; "
            f"expected one of {sorted(HOST_COMMANDS)}. The LLM pass will not run."
        )
        return None
    return SubprocessBackend(HOST_COMMANDS[client], source="local", client=client)


# THE registry ADR-017 names. A dict rather than an if-chain because the whole
# security argument rests on config selecting a KEY here and never supplying a
# value: judge.backend is looked up in this table or refused, so committed
# configuration has no path to a command, an argument vector, an endpoint or a
# credential. Every endpoint and every command lives on this side of the line.
BACKENDS = {
    BACKEND_HOST: _host_backend,
}


def resolve_llm_backend(
    judge_cfg: Dict,
    local_cfg: Dict,
    cli_cmd: Optional[str],
    env: Dict[str, str],
) -> Tuple[Optional[LLMBackend], List[str]]:
    """Pick the backend for this run and collect anything the user should know.

    Precedence, highest first: ADR_KIT_NO_LLM=1 (no backend at all), --llm-cmd,
    ADR_KIT_LLM_CMD, judge.backend. The switch is checked here, not in each
    caller, so it holds for every pass that calls a model: the judge, the
    suggestion pass and the substance check (TASK-221). --llm-cmd and
    ADR_KIT_LLM_CMD are operator-controlled and therefore unrestricted;
    judge.backend is a key looked up in the code-side BACKENDS table and can
    introduce nothing.

    Warnings are returned rather than printed so --show-config can render them
    without a judging run, and so the caller controls ordering.

    Both entry points resolve from `judge.*`: the backend is which model the
    project talks to, not which tool is asking, and a parallel `suggest.backend`
    would be a second place for the same answer to live.
    """
    # Repo-tracked command and model keys are refused at config validation
    # (adr_config.REMOVED_KEYS, ADR-036), so a validated cfg cannot carry one.
    warnings: List[str] = []

    if env.get("ADR_KIT_NO_LLM") == "1":
        warnings.append("ADR_KIT_NO_LLM=1: no model is called; the LLM pass is skipped.")
        return None, warnings
    if cli_cmd:
        return SubprocessBackend(_split_cmd(cli_cmd), source="flag"), warnings
    if env.get("ADR_KIT_LLM_CMD"):
        return (
            SubprocessBackend(_split_cmd(env["ADR_KIT_LLM_CMD"]), source="env"),
            warnings,
        )

    name = str(judge_cfg.get("backend", DEFAULT_BACKEND))
    factory = BACKENDS.get(name)
    if factory is None:
        if name in ("openrouter", "ollama", "openai-compatible"):
            # Retired names get the precise sentence, not a generic enum error:
            # a project that selected one of these made a valid choice once,
            # and deserves to read what replaced it (ADR-036).
            warnings.append(
                f"judge.backend={name!r} was retired by ADR-036: the judge runs "
                f"on the host client's own model. Remove the key to use the "
                f"host backend, or use ADR_KIT_LLM_CMD / --llm-cmd for an "
                f"operator-controlled override. The LLM pass will not run."
            )
        else:
            warnings.append(
                f"judge.backend={name!r} is not one of {list(BACKEND_NAMES)}; "
                f"the LLM pass will not run."
            )
        return None, warnings
    return factory(judge_cfg, local_cfg, warnings), warnings


def find_credential_keys(config: object, path: str = "$") -> List[str]:
    """Return dotted paths of every credential-shaped key in a config document."""
    found: List[str] = []
    if isinstance(config, dict):
        for key, value in config.items():
            child = f"{path}.{key}"
            if isinstance(key, str) and _CREDENTIAL_KEY_RE.match(key.replace("-", "_")):
                found.append(child)
            found.extend(find_credential_keys(value, child))
    elif isinstance(config, list):
        for index, item in enumerate(config):
            found.extend(find_credential_keys(item, f"{path}[{index}]"))
    return found


def credential_refusal_message(path, offenders: List[str]) -> str:
    """The sentence a published credential earns, shared by both entry points.

    The message has to be identical wherever it is raised: a user who fixes
    the file because adr-judge told them to must not meet a differently-worded
    version of the same problem from adr-suggest a second later. No backend
    needs a credential any more (ADR-036), which makes a key in this file
    doubly wrong: published, and useless.
    """
    return (
        f"{path}: refusing to read a credential from configuration "
        f"({', '.join(offenders)}). This file is committed, so a key "
        f"written here is a published key -- and no adr-kit backend takes "
        f"one (ADR-036): the judge runs through the host client's own CLI, "
        f"which carries its own authentication. Delete that key from the "
        f"file BY HAND; no adr-kit command can do it for you, because every "
        f"entry point (including --set-backend) refuses to load the file "
        f"while the key is in it. Then rotate the key: it is already in "
        f"your git history."
    )


# ---------- the machine-local judge config (ADR-025, ADR-049) ----------
#
# One writer for the gitignored companion of .adr-kit.json, shared by
# `adr-judge --set-backend/--record-host-client` and the SessionStart hook, so
# both write atomically and both keep the file out of version control the same
# way.


def atomic_write_json(path, document: Dict) -> None:
    from pathlib import Path

    path = Path(path)
    payload = json.dumps(document, indent=2, sort_keys=True) + "\n"
    temporary = path.with_name(f".{path.name}.tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(temporary, "w", encoding="utf-8", newline="\n") as out:
        out.write(payload)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, path)


def register_git_exclude(adr_dir, name: str) -> None:
    """Best-effort .git/info/exclude entry for a machine-local file.

    .gitignore is committed and belongs to the project; .git/info/exclude is
    per-clone and belongs to this machine, which is the right scope for a file
    that records one operator's client choice. Every failure is silent: a
    missing exclude entry is untidy, not unsafe.
    """
    from pathlib import Path

    adr_dir = Path(adr_dir)
    try:
        located = _locate_git(adr_dir)
        if located is None:
            return
        work_tree, common_dir = located
        exclude = common_dir / "info" / "exclude"
        entry = (adr_dir / name).resolve()
        try:
            relative = entry.relative_to(work_tree).as_posix()
        except ValueError:
            relative = name
        existing = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        if relative in existing.splitlines():
            return
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(exclude, "a", encoding="utf-8", newline="\n") as out:
            out.write(("" if existing.endswith("\n") or not existing else "\n") + relative + "\n")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _locate_git(start):
    """(work tree, common git dir) for `start`, found by walking up; or None.

    No `git` subprocess: the SessionStart hook writes through this and has a
    1000 ms budget (ADR-030), which one process spawn on a cold Windows machine
    can eat. A `.git` directory is the common dir itself; a `.git` file (a linked
    worktree) points at its own git dir, whose `commondir` names the shared one,
    and info/exclude lives there.
    """
    from pathlib import Path

    current = Path(start).resolve()
    for candidate in (current, *current.parents):
        dot_git = candidate / ".git"
        if dot_git.is_dir():
            return candidate, dot_git
        if dot_git.is_file():
            text = dot_git.read_text(encoding="utf-8", errors="replace").strip()
            if not text.startswith("gitdir:"):
                return None
            git_dir = Path(text[len("gitdir:"):].strip())
            if not git_dir.is_absolute():
                git_dir = (candidate / git_dir).resolve()
            common_file = git_dir / "commondir"
            if common_file.is_file():
                common = Path(common_file.read_text(encoding="utf-8").strip())
                git_dir = common if common.is_absolute() else (git_dir / common).resolve()
            return candidate, git_dir
    return None


def _read_json_object(path) -> Optional[Dict]:
    """The object in `path`, {} when the file is absent, None when unusable."""
    from pathlib import Path

    path = Path(path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def write_local_value(adr_dir, block: str, key: str, value):
    """Record one `block.key` value machine-locally, atomically, and untracked."""
    from pathlib import Path

    path = Path(adr_dir) / LOCAL_CONFIG_NAME
    document = _read_json_object(path) or {}
    section = document.get(block)
    if not isinstance(section, dict):
        section = {}
    section[key] = value
    document[block] = section
    atomic_write_json(path, document)
    register_git_exclude(adr_dir, LOCAL_CONFIG_NAME)
    return path


def write_local_judge_value(adr_dir, key: str, value: str):
    """Record one judge value machine-locally, atomically, and keep it untracked."""
    return write_local_value(adr_dir, "judge", key, value)


def record_host_client_if_absent(adr_dir, client: str) -> Optional[str]:
    """Record `client` as the judge host when nothing has been decided yet.

    ADR-049: a default install should leave the LLM passes able to run, and the
    common install route (a client's own plugin install) never runs the
    installer that used to record the host. The session knows which client it
    runs in, so the first session records it. Returns the recorded id, or None
    when it wrote nothing:

    * the client has no host command (an id outside `HOST_COMMANDS`);
    * the project switched the pass off (`judge.llm_enabled: false`);
    * a host client is already recorded -- a person's choice is never replaced;
    * either config file exists but cannot be read -- never clobber it.
    """
    from pathlib import Path

    if client not in HOST_COMMANDS:
        return None
    adr_dir = Path(adr_dir)
    tracked = _read_json_object(adr_dir / ".adr-kit.json")
    local = _read_json_object(adr_dir / LOCAL_CONFIG_NAME)
    if tracked is None or local is None:
        return None
    tracked_judge = tracked.get("judge") if isinstance(tracked.get("judge"), dict) else {}
    local_judge = local.get("judge") if isinstance(local.get("judge"), dict) else {}
    # The effective switch: this machine's value wins over the team's (TASK-233).
    enabled = local_judge.get("llm_enabled", tracked_judge.get("llm_enabled", True))
    if enabled is False:
        return None
    if local_judge.get("host_client"):
        return None
    write_local_judge_value(adr_dir, "host_client", client)
    return client
