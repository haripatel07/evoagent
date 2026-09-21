"""Controlled execution (Phase 10 Stage 3). Restricted; deterministic; safe."""
import subprocess, os, pathlib, time
from enum import Enum
from pydantic import BaseModel
from typing import Optional, List

class ExecutionStatus(str, Enum):
    SUCCESS = "success"
    TEST_FAILURE = "test_failure"
    TIMEOUT = "timeout"
    REJECTED = "rejected"
    EXECUTION_ERROR = "execution_error"
    INCOMPLETE = "incomplete"

class ExecutionResult(BaseModel):
    command_repr: List[str]
    cwd: str
    status: ExecutionStatus
    exit_code: Optional[int] = None
    stdout: str = ""
    stderr: str = ""
    timeout: bool = False
    duration_seconds: Optional[float] = None
    rejection_reason: Optional[str] = None
    truncated: bool = False

class ControlledExecutor:
    DEFAULT_ALLOWLIST = {"pytest", "python"}
    DEFAULT_MAX_OUTPUT = 10000
    DEFAULT_TIMEOUT = 30

    def __init__(
        self,
        repo_root: str,
        allowlist: Optional[set] = None,
        max_output_bytes: int = DEFAULT_MAX_OUTPUT,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        self.root = pathlib.Path(repo_root).resolve()
        if not self.root.exists() or not self.root.is_dir():
            raise ValueError("Invalid repo root")
        self.allowlist = allowlist or self.DEFAULT_ALLOWLIST
        self.max_output = max_output_bytes
        self.timeout = timeout

    def _validate_command(self, cmd: List[str]) -> tuple[bool, str]:
        if not cmd:
            return False, "empty command"
        exe = cmd[0]
        # Reject shell metacharacters / chaining / pipes in any arg
        for arg in cmd:
            for bad in (";", "&&", "||", "|", "<", ">", "$", "`", "\n"):
                if bad in arg:
                    return False, f"unsafe pattern: {bad}"
        # Executable must be basename in allowlist (no absolute paths unless allowed)
        basename = pathlib.Path(exe).name
        if basename not in self.allowlist:
            return False, f"not in allowlist: {basename}"
        return True, ""

    def execute(self, cmd: List[str], cwd: Optional[str] = None) -> ExecutionResult:
        # Validate working directory inside repo
        work = pathlib.Path(cwd or str(self.root)).resolve()
        if not str(work).startswith(str(self.root)):
            return ExecutionResult(
                command_repr=cmd, cwd=str(work), status=ExecutionStatus.REJECTED,
                rejection_reason="working directory outside repository"
            )
        ok, reason = self._validate_command(cmd)
        if not ok:
            return ExecutionResult(
                command_repr=cmd, cwd=str(work), status=ExecutionStatus.REJECTED,
                rejection_reason=reason
            )
        # Run with shell=False, timeout, capture
        start = time.time()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work),
                shell=False,
                capture_output=True,
                timeout=self.timeout,
                env={k: v for k, v in os.environ.items() if not k.startswith("SECRET") and not k.startswith("API_KEY")},
            )
            dur = time.time() - start
            out = proc.stdout.decode("utf-8", errors="ignore")
            err = proc.stderr.decode("utf-8", errors="ignore")
            truncated = len(out) > self.max_output or len(err) > self.max_output
            status = ExecutionStatus.TEST_FAILURE if proc.returncode != 0 else ExecutionStatus.SUCCESS
            return ExecutionResult(
                command_repr=cmd, cwd=str(work), status=status,
                exit_code=proc.returncode, stdout=out[:self.max_output], stderr=err[:self.max_output],
                timeout=False, duration_seconds=round(dur, 3), truncated=truncated,
            )
        except subprocess.TimeoutExpired:
            return ExecutionResult(
                command_repr=cmd, cwd=str(work), status=ExecutionStatus.TIMEOUT,
                timeout=True, duration_seconds=self.timeout,
                rejection_reason="timeout exceeded"
            )
        except Exception as e:
            return ExecutionResult(
                command_repr=cmd, cwd=str(work), status=ExecutionStatus.EXECUTION_ERROR,
                rejection_reason=str(e)
            )
