"""All device commands use the same explicitly selected HDC target."""
import subprocess


class Hdc:
    def __init__(self, executable="hdc", device=None, server=None):
        self.executable = executable
        self.device = device
        self.server = server

    def command(self, *arguments, target=True):
        command = [self.executable]
        if self.server:
            command += ["-s", self.server]
        if target:
            if not self.device:
                raise ValueError("An HDC device must be selected")
            command += ["-t", self.device]
        return command + [str(arg) for arg in arguments]

    def run(self, *arguments, target=True, check=True, timeout=20):
        result = subprocess.run(self.command(*arguments, target=target),
                                text=True, capture_output=True, timeout=timeout)
        output = (result.stderr + result.stdout).strip()
        # HDC can report a transport error in stdout while exiting with status 0.
        reported_failure = "[Fail]" in output or "[Error]" in output or "Device not founded or connected" in output
        if check and (result.returncode or reported_failure):
            raise RuntimeError(output
                               or f"HDC exited with {result.returncode}")
        return result

    def select_device(self, requested=None):
        targets = self.run("list", "targets", target=False).stdout.splitlines()
        targets = [line.strip() for line in targets if line.strip() and line.strip() != "[Empty]"]
        if requested:
            if requested not in targets:
                raise RuntimeError(f"HDC target {requested} is not connected; targets: {targets}")
            self.device = requested
        elif len(targets) == 1:
            self.device = targets[0]
        else:
            raise RuntimeError(f"Specify --device when zero or multiple targets are present: {targets}")
        return self.device

    def touch(self, point):
        return self.run("shell", "uinput", "-T", "-c", *point)

    def swipe(self, start, end, duration_ms):
        return self.run("shell", "uinput", "-T", "-m", *start, *end, duration_ms)

    def key(self, codes):
        arguments = ["shell", "uinput", "-K"]
        for code in codes:
            arguments += ["-d", code]
        for code in reversed(codes):
            arguments += ["-u", code]
        return self.run(*arguments)
