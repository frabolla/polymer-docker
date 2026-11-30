"""Cross-platform launcher, TUI alignment, and fork-attribution checks."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UNIX_TUI = ROOT / "start-polymer.command"
UNIX_LAUNCHER = ROOT / "docker" / "launchers" / "Start-Polymer-macOS-Linux.command"
WIN_TUI = ROOT / "docker" / "launchers" / "polymer-tui.ps1"
WIN_LAUNCHER = ROOT / "docker" / "launchers" / "Start-Polymer-Windows.bat"
WIN_ROOT_LAUNCHER = ROOT / "start-polymer.bat"
UNIX_INSTALL = ROOT / "Install" / "install-macOS-Linux.sh"
WIN_INSTALL = ROOT / "Install" / "install-Windows.ps1"
INSTALL_README = ROOT / "Install" / "README.md"
INSTALL_LEGGIMI = ROOT / "Install" / "LEGGIMI.md"


def test_launchers_exist_and_reference_upstream():
    for path in (
        UNIX_TUI,
        UNIX_LAUNCHER,
        WIN_TUI,
        WIN_LAUNCHER,
        WIN_ROOT_LAUNCHER,
        UNIX_INSTALL,
        WIN_INSTALL,
        INSTALL_README,
        INSTALL_LEGGIMI,
    ):
        assert path.is_file(), f"Missing launcher: {path}"

    for tui in (UNIX_TUI, WIN_TUI):
        text = tui.read_text(encoding="utf-8")
        assert "https://github.com/hygeos/polymer" in text
        assert "HYGEOS" in text
        assert "Francesco Tarini" in text
        assert "@frabolla" in text
        assert "FORK" in text.upper()


def test_unix_shell_scripts_valid_syntax():
    for script in (UNIX_TUI, UNIX_LAUNCHER, UNIX_INSTALL, ROOT / "docker" / "entrypoint.sh"):
        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        assert res.returncode == 0, f"bash -n failed for {script}: {res.stderr}"


def test_unix_tui_box_lines_have_uniform_width():
    """Every box line rendered by tui_draw must have the exact same visual width."""
    for lang in ("en", "it"):
        cmd = (
            f'source "{UNIX_TUI}" --help >/dev/null 2>&1 || true; '
            f'POLYMER_TUI_LANG={lang} bash -c \''
            f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
            f'TUI_DOCKER_INSTALLED=1 TUI_DOCKER_OK=1 TUI_RUNNING=1 '
            f'TUI_STATS="123.4MiB / 7.77GiB (1.55%) · CPU 0.12%"; '
            f'tui_draw 0\''
        )
        res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        box_lines = [
            ln.replace("\x1b[H", "").replace("\x1b[K", "").replace("\x1b[J", "")
            for ln in res.stdout.splitlines()
            if ln.strip() and any(ch in ln for ch in ("╭", "│", "├", "╰"))
        ]
        assert len(box_lines) >= 15
        widths = {len(ln) for ln in box_lines}
        assert len(widths) == 1, f"Misaligned TUI box lines ({lang}): {[(len(l), l) for l in box_lines]}"


def test_unix_tui_help_and_about_commands():
    for lang in ("en", "it"):
        for sub in ("help", "about"):
            res = subprocess.run(
                ["bash", str(UNIX_TUI), sub],
                env={"PATH": "/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": lang},
                capture_output=True,
                text=True,
            )
            assert res.returncode == 0, res.stderr
            assert "https://github.com/hygeos/polymer" in res.stdout
            assert "HYGEOS" in res.stdout
            assert "Francesco Tarini" in res.stdout


def test_launchers_ui_mode_defaults_classic_and_supports_beta():
    for tui in (UNIX_TUI, WIN_TUI):
        text = tui.read_text(encoding="utf-8")
        assert "--beta" in text
        assert "--classic" in text
        assert "/?ui=beta" in text

    res_help = subprocess.run(
        ["bash", str(UNIX_TUI), "help", "--beta"],
        env={"PATH": "/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": "en"},
        capture_output=True,
        text=True,
    )
    assert res_help.returncode == 0, res_help.stderr
    assert "--beta" in res_help.stdout

    # Verify default UI_MODE is classic and browser_url resolves properly
    cmd = (
        f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
        f'echo "DEFAULT=$UI_MODE"; '
        f'echo "DEF_URL=$(browser_url)"; '
        f'UI_MODE=beta; '
        f'echo "BETA_URL=$(browser_url)"'
    )
    res_mode = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    assert res_mode.returncode == 0, res_mode.stderr
    assert "DEFAULT=classic" in res_mode.stdout
    assert "DEF_URL=http://localhost:8501\n" in res_mode.stdout
    assert "BETA_URL=http://localhost:8501/?ui=beta" in res_mode.stdout


def test_unix_tui_cli_submenu_box_lines_have_uniform_width():
    """Every box line rendered by tui_cli_draw must have the exact same visual width."""
    for lang in ("en", "it"):
        for running in (0, 1):
            cmd = (
                f'POLYMER_TUI_LANG={lang} bash -c \''
                f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
                f'TUI_RUNNING={running}; '
                f'tui_cli_draw 0\''
            )
            res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            box_lines = [
                ln.replace("\x1b[H", "").replace("\x1b[K", "").replace("\x1b[J", "")
                for ln in res.stdout.splitlines()
                if ln.strip() and any(ch in ln for ch in ("╭", "│", "├", "╰"))
            ]
            assert len(box_lines) >= 12
            widths = {len(ln) for ln in box_lines}
            assert len(widths) == 1, f"Misaligned CLI TUI box lines ({lang}, running={running}): {[(len(l), l) for l in box_lines]}"
            joined = "\n".join(box_lines)
            assert "polymer.get_auxdata" in joined
            assert "polymer.ancillary_era5" in joined
            assert "polymer.postprocess_modis" in joined


def test_unix_cli_path_mapping(tmp_path):
    """_map_container_path maps relative, repo data/*, dirs.env, and /data/* paths safely."""
    fake_repo = tmp_path / "repo"
    (fake_repo / "data" / "config").mkdir(parents=True)
    custom_in = tmp_path / "ext_input"
    custom_out = tmp_path / "ext_output"
    custom_in.mkdir()
    custom_out.mkdir()
    (fake_repo / "data" / "config" / "dirs.env").write_text(
        f"POLYMER_INPUT_DIR={custom_in}\nPOLYMER_OUTPUT_DIR={custom_out}\n",
        encoding="utf-8",
    )

    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"
echo "REL_IN=$(_map_container_path input S3A_test.SEN3)"
echo "REL_OUT=$(_map_container_path output result.nc)"
echo "DOT_OUT=$(_map_container_path output .)"
echo "DATA_IN=$(_map_container_path input ./data/input/sub/scene.nc)"
echo "DATA_OUT=$(_map_container_path output data/output/sub/out.nc)"
echo "REPO_IN=$(_map_container_path input "{fake_repo}/data/input/a.L1C")"
echo "ENV_IN=$(_map_container_path input "{custom_in}/custom.SEN3")"
echo "ENV_OUT=$(_map_container_path output "{custom_out}/custom.nc")"
echo "ENV_IN_DIR=$(_map_container_path input "{custom_in}/")"
echo "CONT_PATH=$(_map_container_path input /data/output/already_in_container.nc)"
"""
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert "REL_IN=/data/input/S3A_test.SEN3\n" in res.stdout
    assert "REL_OUT=/data/output/result.nc\n" in res.stdout
    assert "DOT_OUT=/data/output\n" in res.stdout
    assert "DATA_IN=/data/input/sub/scene.nc\n" in res.stdout
    assert "DATA_OUT=/data/output/sub/out.nc\n" in res.stdout
    assert "REPO_IN=/data/input/a.L1C\n" in res.stdout
    assert "ENV_IN=/data/input/custom.SEN3\n" in res.stdout
    assert "ENV_OUT=/data/output/custom.nc\n" in res.stdout
    assert "ENV_IN_DIR=/data/input\n" in res.stdout
    assert "CONT_PATH=/data/output/already_in_container.nc\n" in res.stdout

    # Traversal and outside absolute paths must be rejected
    for bad in ("../secret.nc", "sub/../../etc/passwd", "/etc/passwd", "C:\\Windows\\win.ini", ""):
        bad_res = subprocess.run(
            ["bash", "-c", f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; _map_container_path input {bad!r}'],
            capture_output=True,
            text=True,
        )
        assert bad_res.returncode != 0, f"Unsafe path was unexpectedly accepted: {bad!r}"


def test_unix_cli_help_and_dispatch_with_mock_docker(tmp_path):
    """CLI subcommands print help and invoke docker exec / compose run properly."""
    for lang in ("en", "it"):
        for args in (["cli", "help"], ["cli"]):
            res = subprocess.run(
                ["bash", str(UNIX_TUI), *args],
                env={"PATH": "/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": lang},
                capture_output=True,
                text=True,
            )
            assert res.returncode == 0, res.stderr
            for kw in ("polymer", "get_auxdata", "ancillary_era5", "postprocess_modis", "shell", "exec"):
                assert kw in res.stdout

    # Unknown cli subcommand and empty cli exec must fail
    for bad_args in (["cli", "nonexistent"], ["cli", "exec"]):
        res = subprocess.run(
            ["bash", str(UNIX_TUI), *bad_args],
            env={"PATH": "/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": "en"},
            capture_output=True,
            text=True,
        )
        assert res.returncode != 0

    # Mock docker binary to inspect exec (running) vs compose run (stopped)
    fake_repo = tmp_path / "repo"
    fake_repo.mkdir()
    fake_tui = fake_repo / "start-polymer.command"
    fake_tui.write_text(UNIX_TUI.read_text(encoding="utf-8"), encoding="utf-8")
    fake_tui.chmod(0o755)
    (fake_repo / "docker").mkdir()
    (fake_repo / "docker" / "docker-compose.yml").write_text("", encoding="utf-8")

    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    log_file = tmp_path / "docker.log"
    mock_docker = mock_bin / "docker"
    mock_docker.write_text(
        f"""#!/usr/bin/env bash
echo "ARGS:$*" >> "{log_file}"
case "$1:$2:$3" in
  compose:version:*) exit 0 ;;
  info:*) exit 0 ;;
  image:inspect:*) exit 0 ;;
  inspect:-f:*)
    if [ "${{MOCK_RUNNING:-0}}" = "1" ]; then
      echo "true"
    else
      echo "false"
    fi
    exit 0
    ;;
esac
exit 0
""",
        encoding="utf-8",
    )
    mock_docker.chmod(0o755)

    env_base = {
        "PATH": f"{mock_bin}:/usr/bin:/bin:/usr/local/bin",
        "POLYMER_TUI_LANG": "en",
    }

    # 1) Stopped container -> docker compose ... run --rm --no-deps --entrypoint ... -T polymer ...
    res_stopped = subprocess.run(
        ["bash", str(fake_tui), "cli", "polymer", "scene.SEN3", "out.nc", "-fmt", "netcdf4"],
        env={**env_base, "MOCK_RUNNING": "0"},
        capture_output=True,
        text=True,
    )
    assert res_stopped.returncode == 0, res_stopped.stderr
    lines = log_file.read_text(encoding="utf-8").splitlines()
    run_line = [ln for ln in lines if "compose " in ln and " run " in ln][-1]
    assert "--rm --no-deps --entrypoint  -e HOME=/data/config -T" in run_line
    assert "polymer micromamba run -n polymer python -c from polymer.cli import main; import sys; main(sys.argv[1:]) /data/input/scene.SEN3 /data/output/out.nc -fmt netcdf4" in run_line

    # 2) Running container -> docker exec ... polymer-gui ...
    log_file.unlink()
    for cmd_args in (
        ["cli", "auxdata"],
        ["cli", "era5", "2024-01-01", "2024-01-02", "--time_resolution", "3"],
        ["cli", "modis", "out.nc", "modis_out", "--kernel", "3x3", "--no-compress"],
        ["cli", "exec", "python", "--version"],
        ["--beta", "cli", "polymer", "-fmt", "hdf4", "scene.SEN3", "out.hdf"],
    ):
        res_run = subprocess.run(
            ["bash", str(fake_tui), *cmd_args],
            env={**env_base, "MOCK_RUNNING": "1"},
            capture_output=True,
            text=True,
        )
        assert res_run.returncode == 0, f"{cmd_args}: {res_run.stderr}"

    exec_lines = [ln for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.startswith("ARGS:exec ")]
    assert len(exec_lines) == 5
    assert "micromamba run -n polymer python -m polymer.get_auxdata" in exec_lines[0]
    assert "micromamba run -n polymer python -m polymer.ancillary_era5 2024-01-01 2024-01-02 --time_resolution 3" in exec_lines[1]
    assert "micromamba run -n polymer python -m polymer.postprocess_modis /data/output/out.nc /data/output/modis_out --kernel 3x3 --no-compress" in exec_lines[2]
    assert "micromamba run -n polymer python --version" in exec_lines[3]
    assert "from polymer.cli import main; import sys; main(sys.argv[1:]) -fmt hdf4 /data/input/scene.SEN3 /data/output/out.hdf" in exec_lines[4]
    assert (fake_repo / "data" / "output" / "modis_out").is_dir()


def test_windows_launcher_cli_parity_and_structure():
    """Verify Windows PowerShell launcher includes CLI subcommands, TUI submenu, and balanced braces."""
    text = WIN_TUI.read_text(encoding="utf-8")
    for expected in (
        "$Script:SubCliArgs",
        "function Resolve-ContainerPath",
        "function Invoke-InContainer",
        "function Do-Cli",
        "function Draw-CliTui",
        "function Do-CliTui",
        "Official Polymer CLI (terminal)",
        "Polymer CLI ufficiale (terminale)",
        "from polymer.cli import main; import sys; main(sys.argv[1:])",
        "polymer.get_auxdata",
        "polymer.ancillary_era5",
        "polymer.postprocess_modis",
        "--entrypoint=",
    ):
        assert expected in text, f"Missing in polymer-tui.ps1: {expected}"

    assert text.count("{") == text.count("}"), "Unbalanced curly braces in polymer-tui.ps1"


def test_dockerfile_has_polymer_cli_wrapper():
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert "/usr/local/bin/polymer" in dockerfile
    assert "from polymer.cli import main" in dockerfile
