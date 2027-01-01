#!/usr/bin/env python3
"""Checks challenges against the rules in CONTRIBUTING.md.

Called by "./ctf.sh check". Nothing is built or started, and the generated
flags are only used to make sure that they do not appear in other files.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEVELS = ("easy", "medium", "hard", "expert")
ID_PATTERN = re.compile(r"[0-9]{2}-[a-z0-9]+(-[a-z0-9]+)*")
FLAG_PATTERN = re.compile(r"CTF\{[a-z0-9_]+_[0-9a-f]{16}\}")
REQUIRED = ("BRIEFING.md", "README.md", "challenge.conf", "deploy.sh", "docker-compose.yml")


class Check:
    def __init__(self, challenge_id):
        self.id = challenge_id
        self.name = challenge_id.partition("-")[2]
        self.dir = ROOT / "challenges" / challenge_id
        self.errors, self.warnings = [], []
        self.level, self.flags, self.secrets = "", [], []

    def error(self, text):
        self.errors.append(text)

    def warn(self, text):
        self.warnings.append(text)

    def run(self):
        self.check_name()
        missing = [name for name in REQUIRED if not (self.dir / name).is_file()]
        for name in missing:
            self.error(f"{name} is missing")
        if "challenge.conf" not in missing:
            self.check_conf()
        if "deploy.sh" not in missing:
            self.check_deploy_script()
        if "docker-compose.yml" not in missing:
            self.check_compose()
        self.check_documents()
        self.check_files()

    def check_name(self):
        if not ID_PATTERN.fullmatch(self.id):
            self.error("folder name must look like 05-short-name (lower case, digits, dashes)")
        number = self.id.partition("-")[0]
        for other in (ROOT / "challenges").iterdir():
            if other.name == self.id or not other.is_dir():
                continue
            if other.name.partition("-")[0] == number:
                self.error(f"number {number} is also used by {other.name}, so both get the same port")
            if other.name.partition("-")[2] == self.name:
                self.error(f"short name '{self.name}' is also used by {other.name}")

    def check_conf(self):
        script = ('set -eu; source "$1"; echo "$LEVEL"; echo "${FLAGS[*]}"; echo "${SECRETS[*]}"')
        result = subprocess.run(["bash", "-c", script, "bash", str(self.dir / "challenge.conf")],
                                capture_output=True, text=True)
        if result.returncode != 0:
            self.error(f"challenge.conf must set LEVEL, FLAGS and SECRETS: {result.stderr.strip()}")
            return
        level, flags, secrets = result.stdout.split("\n")[:3]
        self.level, self.flags, self.secrets = level, flags.split(), secrets.split()
        if self.level not in LEVELS:
            self.error(f"LEVEL must be one of {', '.join(LEVELS)}")
        if not self.flags:
            self.error("FLAGS is empty")
        for flag in self.flags:
            if not re.fullmatch(r"FLAG(_[A-Z0-9]+)*", flag):
                self.error(f"flag variable {flag} must be FLAG or start with FLAG_")
        for secret in self.secrets:
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", secret) or secret.startswith("FLAG"):
                self.error(f"secret variable {secret} must be upper case and not start with FLAG")

    def check_deploy_script(self):
        script = self.dir / "deploy.sh"
        if not os.access(script, os.X_OK):
            self.error("deploy.sh is not executable")
        if script.read_bytes() != (ROOT / "tools/template/deploy.sh").read_bytes():
            self.error("deploy.sh differs from tools/template/deploy.sh")

    def check_compose(self):
        text = (self.dir / "docker-compose.yml").read_text()
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        used = set(re.findall(r"(?<!\$)\$\{?([A-Za-z_][A-Za-z0-9_]*)", code))
        declared = set(self.flags + self.secrets)
        for var in sorted(used - declared):
            self.error(f"docker-compose.yml uses {var}, which challenge.conf does not declare")
        for var in sorted(declared - used):
            self.error(f"{var} is declared in challenge.conf but not used in docker-compose.yml")

        config = self.load_compose(used | declared)
        if config is None:
            return
        for name, service in config.get("services", {}).items():
            self.check_service(name, service)
        self.check_networks(config)

    def load_compose(self, variables):
        """Resolves the Compose file with placeholder values instead of the real flags."""
        env = {key: value for key, value in os.environ.items() if key not in variables}
        with tempfile.NamedTemporaryFile("w", suffix=".env") as env_file:
            env_file.writelines(f"{var}=placeholder-{var}\n" for var in sorted(variables))
            env_file.flush()
            result = subprocess.run(
                ["docker", "compose", "--project-directory", str(self.dir), "--env-file", env_file.name,
                 "--project-name", f"ctf-{self.id}", "config", "--format", "json"],
                capture_output=True, text=True, env=env)
        if result.returncode != 0:
            self.error(f"docker-compose.yml is not valid: {result.stderr.strip()}")
            return None
        return json.loads(result.stdout)

    def check_service(self, name, service):
        where = f"service {name}:"
        if service.get("ports"):
            self.error(f"{where} publishes ports, only the gateway may do that")
        if service.get("privileged"):
            self.error(f"{where} is privileged")
        for key in ("network_mode", "pid", "ipc", "userns_mode", "uts", "cgroup"):
            if service.get(key) == "host":
                self.error(f"{where} {key} is 'host'")
        if service.get("devices"):
            self.error(f"{where} has access to devices of the server")
        if "ALL" not in [cap.upper() for cap in service.get("cap_drop") or []]:
            self.error(f"{where} cap_drop: [ALL] is missing")
        for key in ("mem_limit", "pids_limit", "cpus"):
            if not service.get(key):
                self.error(f"{where} {key} is missing")
        if not self.has_healthcheck(service):
            self.error(f"{where} has no health check")

        if "placeholder-" in json.dumps(service.get("build") or {}):
            self.error(f"{where} passes a flag or secret to the build, which stores it in the image")
        for volume in service.get("volumes") or []:
            if volume.get("type") != "bind":
                continue
            source = Path(volume["source"]).resolve()
            if not source.is_relative_to(self.dir):
                self.error(f"{where} mounts {source}, which is outside the challenge folder")
            elif not volume.get("read_only"):
                self.error(f"{where} mounts {source.name} writable, add :ro")

        # Some challenges need these exceptions, so they do not fail the check.
        if service.get("cap_add"):
            self.warn(f"{where} adds capabilities ({', '.join(service['cap_add'])}), explain why in a comment")
        if not any(option.startswith("no-new-privileges") and not option.endswith("false")
                   for option in service.get("security_opt") or []):
            self.warn(f"{where} no-new-privileges is not set, explain why in a comment")
        if not service.get("read_only"):
            self.warn(f"{where} the file system is writable, make sure that reset is enough to clean up")
        image = service.get("image", "")
        if image and "build" not in service and (":" not in image.rpartition("/")[2] or image.endswith(":latest")):
            self.warn(f"{where} image {image} has no fixed version")

    def has_healthcheck(self, service):
        healthcheck = service.get("healthcheck")
        if healthcheck:
            return not healthcheck.get("disable") and healthcheck.get("test") != ["NONE"]
        build = service.get("build")
        if not build:
            return False
        dockerfile = Path(build["context"]) / build.get("dockerfile", "Dockerfile")
        return dockerfile.is_file() and bool(
            re.search(r"^HEALTHCHECK\s+(?!NONE)", dockerfile.read_text(), re.MULTILINE))

    def check_networks(self, config):
        networks = config.get("networks", {})
        edge = [key for key, network in networks.items() if (network or {}).get("name") == f"ctf-{self.id}"]
        if not edge or not networks[edge[0]].get("external"):
            self.error(f"the external network ctf-{self.id} is missing")
            return
        for key, network in networks.items():
            if key == edge[0]:
                continue
            if network.get("external"):
                self.error(f"network {key} is external, only ctf-{self.id} may be")
            elif not network.get("internal"):
                self.error(f"network {key} needs 'internal: true'")
        on_edge = [(name, service["networks"][edge[0]] or {})
                   for name, service in config.get("services", {}).items()
                   if edge[0] in (service.get("networks") or {})]
        if len(on_edge) != 1:
            self.error(f"exactly one service must join ctf-{self.id}, found {len(on_edge)}")
        elif self.id not in (on_edge[0][1].get("aliases") or []):
            self.error(f"service {on_edge[0][0]}: needs the alias {self.id}")

    def check_documents(self):
        formats = [f"CTF{{{self.name.replace('-', '_')}{flag.removeprefix('FLAG').lower()}_<16 hex digits>}}"
                   for flag in self.flags]
        sections = {
            "BRIEFING.md": ["**Level:**", "**Goal:**", "**Flag format:**", "You share this instance", "in scope"],
            "README.md": ["Contains spoilers", "**Level:**", "**Flag format:**", "**Flag location:**"],
        }
        for document, required in sections.items():
            path = self.dir / document
            if not path.is_file():
                continue
            text = path.read_text()
            for part in required:
                if part not in text:
                    self.error(f"{document} does not contain '{part}'")
            if self.level and f"**Level:** {self.level}" not in text:
                self.error(f"{document} does not state the level from challenge.conf ({self.level})")
            for flag_format in formats:
                if flag_format not in text:
                    self.error(f"{document} does not contain the flag format {flag_format}")
        if f"(challenges/{self.id}/)" not in (ROOT / "README.md").read_text():
            self.warn("the table in the main README.md has no row for this challenge")

    def check_files(self):
        secrets = {}
        env_file = self.dir / ".env"
        if env_file.is_file():
            for line in env_file.read_text().splitlines():
                key, separator, value = line.partition("=")
                if separator and not key.startswith("#") and value:
                    secrets[key] = value
        todo = []
        for path in sorted(self.dir.rglob("*")):
            if path == env_file or not path.is_file() or "__pycache__" in path.parts:
                continue
            name = path.relative_to(self.dir)
            if path.name == ".env":
                self.error(f"{name}: only the generated .env in the challenge folder is allowed")
                continue
            text = path.read_bytes().decode("utf-8", "replace")
            if FLAG_PATTERN.search(text):
                self.error(f"{name} contains a complete flag")
            for key, value in secrets.items():
                if value in text:
                    self.error(f"{name} contains the generated value of {key}")
            if "TODO" in text:
                todo.append(str(name))
        if todo:
            self.warn(f"TODO left in {', '.join(todo)}")


def main():
    failed = False
    for challenge_id in sys.argv[1:]:
        check = Check(challenge_id)
        check.run()
        failed = failed or bool(check.errors)
        print(f"{challenge_id}: {'failed' if check.errors else 'ok'}")
        for text in check.errors:
            print(f"  error: {text}")
        for text in check.warnings:
            print(f"  warning: {text}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
