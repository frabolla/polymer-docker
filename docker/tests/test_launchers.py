"""Cross-platform launcher, TUI alignment, and fork-attribution checks."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
UNIX_TUI = ROOT / "start-polymer-macOS-Linux.command"
UNIX_LAUNCHER = ROOT / "docker" / "launchers" / "Start-Polymer-macOS-Linux.command"
WIN_TUI = ROOT / "docker" / "launchers" / "polymer-tui.ps1"
WIN_LAUNCHER = ROOT / "docker" / "launchers" / "Start-Polymer-Windows.bat"
WIN_ROOT_LAUNCHER = ROOT / "start-polymer-Windows.bat"
WIN_PS1_LAUNCHER = ROOT / "start-polymer-Windows.ps1"
UNIX_INSTALL = ROOT / "Install" / "install-macOS-Linux.sh"
WIN_INSTALL = ROOT / "Install" / "install-Windows.ps1"
WIN_INSTALL_BAT = ROOT / "Install" / "install-Windows.bat"
INSTALL_README = ROOT / "Install" / "README.md"
INSTALL_LEGGIMI = ROOT / "Install" / "LEGGIMI.md"


def test_launchers_exist_and_reference_upstream():
    for path in (
        UNIX_TUI,
        UNIX_LAUNCHER,
        WIN_TUI,
        WIN_LAUNCHER,
        WIN_ROOT_LAUNCHER,
        WIN_PS1_LAUNCHER,
        UNIX_INSTALL,
        WIN_INSTALL,
        WIN_INSTALL_BAT,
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
            ln.replace("\x1b[H", "").replace("\x1b[K", "").replace("\x1b[J", "").replace("\x1b[?2026h", "").replace("\x1b[?2026l", "")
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
                ln.replace("\x1b[H", "").replace("\x1b[K", "").replace("\x1b[J", "").replace("\x1b[?2026h", "").replace("\x1b[?2026l", "")
                for ln in res.stdout.splitlines()
                if ln.strip() and any(ch in ln for ch in ("╭", "│", "├", "╰"))
            ]
            assert len(box_lines) >= 12
            widths = {len(ln) for ln in box_lines}
            assert len(widths) == 1, f"Misaligned CLI TUI box lines ({lang}, running={running}): {[(len(l), l) for l in box_lines]}"
            joined = "\n".join(box_lines)
            assert "polymer-v4" in joined
            assert "polymer.get_auxdata" in joined
            assert "polymer.v4.ancillary_era5" in joined
            assert "polymer.postprocess_olci" in joined
            assert "polymer.v4.postprocess_modis" in joined
            assert "polymer.v4.postprocess_viirs" in joined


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
            for kw in ("polymer", "polymer-v4", "get_auxdata", "ancillary_era5", "postprocess_olci", "postprocess_modis", "postprocess_viirs", "shell", "exec"):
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
    fake_tui = fake_repo / "start-polymer-macOS-Linux.command"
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
        ["bash", str(fake_tui), "cli", "polymer", "scene.SEN3", "out.nc", "-j", "-1"],
        env={**env_base, "MOCK_RUNNING": "0"},
        capture_output=True,
        text=True,
    )
    assert res_stopped.returncode == 0, res_stopped.stderr
    lines = log_file.read_text(encoding="utf-8").splitlines()
    run_line = [ln for ln in lines if "compose " in ln and " run " in ln][-1]
    assert "--rm --no-deps --entrypoint  -e HOME=/data/config -T" in run_line
    assert " polymer sh -c " in run_line and "/entrypoint.sh --exec" in run_line
    assert " polymer-cli micromamba run -n polymer python -c import sys; sys.path.insert(0, '/app'); import credentials as _c; from polymer.cli import main; _c.run_with_earthdata(main, sys.argv[1:]) /data/input/scene.SEN3 /data/output/out.nc -j -1" in run_line

    # 2) Running container -> docker exec ... polymer-gui ...
    log_file.unlink()
    for cmd_args in (
        ["cli", "auxdata"],
        ["cli", "era5", "2024-01-01", "2024-01-02", "--time_resolution", "3"],
        ["cli", "olci", "out.nc", "olci_out", "--size", "40", "--kernel", "13x13", "--no-compress"],
        ["cli", "modis", "out.nc", "modis_out", "--kernel", "3x3", "--thres_postfilter_std", "0.004", "--postfilter_kernel", "3x5", "--no-compress"],
        ["cli", "viirs", "out.nc", "viirs_out", "--thres_Rnir", "0.06", "--thres_Rcloud_std", "none", "--no-compress"],
        ["cli", "exec", "python", "--version"],
        ["cli", "polymer-v4", "-fmt", "hdf4", "scene.SEN3", "out.hdf"],
        ["cli", "polymer", "scene.SEN3", "-o", "sub_dir", "-j", "2"],
    ):
        res_run = subprocess.run(
            ["bash", str(fake_tui), *cmd_args],
            env={**env_base, "MOCK_RUNNING": "1"},
            capture_output=True,
            text=True,
        )
        assert res_run.returncode == 0, f"{cmd_args}: {res_run.stderr}"

    exec_lines = [ln for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.startswith("ARGS:exec ")]
    assert len(exec_lines) == 8
    assert "micromamba run -n polymer python -m polymer.get_auxdata" in exec_lines[0]
    # Through the wrapper that provides the saved Copernicus key.
    assert "_c.run_with_earthdata(runpy.run_module, 'polymer.v4.ancillary_era5', run_name='__main__', alter_sys=True) 2024-01-01 2024-01-02 --time_resolution 3" in exec_lines[1]
    assert "micromamba run -n polymer python -m polymer.postprocess_olci /data/output/out.nc /data/output/olci_out --size 40 --kernel 13x13 --no-compress" in exec_lines[2]
    assert "micromamba run -n polymer python -m polymer.v4.postprocess_modis /data/output/out.nc /data/output/modis_out --kernel 3x3 --thres_postfilter_std 0.004 --postfilter_kernel 3x5 --no-compress" in exec_lines[3]
    assert "micromamba run -n polymer python -m polymer.v4.postprocess_viirs /data/output/out.nc /data/output/viirs_out --thres_Rnir 0.06 --thres_Rcloud_std none --no-compress" in exec_lines[4]
    assert "micromamba run -n polymer python --version" in exec_lines[5]
    assert "from polymer.v4.cli import main; _c.run_with_earthdata(main, sys.argv[1:]) -fmt hdf4 /data/input/scene.SEN3 /data/output/out.hdf" in exec_lines[6]
    assert "from polymer.cli import main; _c.run_with_earthdata(main, sys.argv[1:]) /data/input/scene.SEN3 -o /data/output/sub_dir -j 2" in exec_lines[7]
    assert (fake_repo / "data" / "output" / "olci_out").is_dir()
    assert (fake_repo / "data" / "output" / "modis_out").is_dir()
    assert (fake_repo / "data" / "output" / "viirs_out").is_dir()


def test_windows_launcher_cli_parity_and_structure():
    """Verify Windows PowerShell & CMD launchers include CLI subcommands, TUI submenu, and safe wrappers."""
    text = WIN_TUI.read_text(encoding="utf-8")
    for expected in (
        "$Script:SubCliArgs",
        "$CliArgs = @($args",
        "PolymerTui.PolymerWinConsole",
        "function Resolve-ContainerPath",
        "function Test-ComposeSupportsProgress",
        "BUILDKIT_PROGRESS",
        "COMPOSE_PROGRESS",
        "--progress=",
        "function Invoke-InContainer",
        "function Do-Cli",
        "function Draw-CliTui",
        "function Do-CliTui",
        "Official Polymer CLI (terminal)",
        "Polymer CLI ufficiale (terminale)",
        "from polymer.cli import main; _c.run_with_earthdata(main, sys.argv[1:])",
        "from polymer.v4.cli import main; _c.run_with_earthdata(main, sys.argv[1:])",
        "polymer.get_auxdata",
        "polymer.v4.ancillary_era5",
        "polymer.postprocess_olci",
        "polymer.v4.postprocess_modis",
        "polymer.v4.postprocess_viirs",
        "--thres_postfilter_std",
        "--postfilter_kernel",
        "--entrypoint=",
        "docker desktop stop",
        "WebShutdownTriggered",
    ):
        assert expected in text, f"Missing in polymer-tui.ps1: {expected}"

    unix_text = UNIX_TUI.read_text(encoding="utf-8")
    assert "docker desktop stop" in unix_text
    assert "_close_browser_tabs" in unix_text
    assert "close_browser_tab" in unix_text
    assert "tell application appName" not in unix_text
    assert 'tell application "$app"' in unix_text

    assert text.rstrip().endswith("exit 0")
    for ps1 in (WIN_TUI, WIN_PS1_LAUNCHER, WIN_INSTALL):
        ps_text = ps1.read_text(encoding="utf-8")
        ps_text.encode("ascii")
        assert ps_text.count("{") == ps_text.count("}"), f"Unbalanced curly braces in {ps1.name}"

    ps1_root = WIN_PS1_LAUNCHER.read_text(encoding="utf-8")
    assert "polymer-tui.ps1" in ps1_root
    assert "@args" in ps1_root

    win_bat = WIN_LAUNCHER.read_text(encoding="utf-8")
    assert "if not defined PS_EXE" in win_bat
    # The argument is not expanded inside a comparison, and no bare "where" that would
    # also run a file planted in the current folder.
    assert "if not [%1]==[]" in win_bat and '"%~1"' not in win_bat
    assert "where powershell" not in win_bat
    assert "-ExecutionPolicy Bypass" in win_bat

    install_bat = WIN_INSTALL_BAT.read_text(encoding="utf-8")
    assert "install-Windows.ps1" in install_bat
    assert "[Net.SecurityProtocolType]::Tls12" in install_bat
    assert "irm -UseBasicParsing https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex" in install_bat
    assert "-ExecutionPolicy Bypass" in install_bat

    for bat in (WIN_ROOT_LAUNCHER, WIN_LAUNCHER, WIN_INSTALL_BAT):
        raw_bat = bat.read_bytes()
        assert b"\r\n" in raw_bat, f"{bat.name} must use CRLF line endings"
        assert b"\n" not in raw_bat.replace(b"\r\n", b""), f"{bat.name} contains bare LF line endings"


def test_dockerfile_has_polymer_cli_wrapper():
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert "/usr/local/bin/polymer" in dockerfile
    assert "from polymer.cli import main" in dockerfile


def test_unix_tui_key_reader_handles_csi_and_mouse_sequences():
    """Verify _tui_read_key consumes multi-byte escape, function, and mouse sequences cleanly."""
    script = (
        f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
        f'while _tui_read_key; do printf "TOK=%s\\n" "$TUI_KEY_TOKEN"; done'
    )
    # Sequence stream: Up, Down, SS3 Up, PageUp, PageDown, F5 ([15~), Shift+Up ([1;2A),
    # SGR mouse up, SGR mouse down, X10 mouse ([Mabc), Alt+x, Enter, 'c'
    payload = (
        b"\x1b[A"
        b"\x1b[B"
        b"\x1bOA"
        b"\x1b[5~"
        b"\x1b[6~"
        b"\x1b[15~"
        b"\x1b[1;2A"
        b"\x1b[<64;30;10M"
        b"\x1b[<65;30;10M"
        b"\x1b[Mabc"
        b"\x1bx"
        b"\n"
        b"c"
    )
    res = subprocess.run(
        ["bash", "-c", script],
        input=payload,
        capture_output=True,
        timeout=10,
    )
    assert res.returncode == 0, res.stderr.decode("utf-8", errors="replace")
    tokens = [
        ln.split("=", 1)[1]
        for ln in res.stdout.decode("utf-8").splitlines()
        if ln.startswith("TOK=")
    ]
    assert tokens == [
        "UP",      # \x1b[A
        "DOWN",    # \x1b[B
        "UP",      # \x1bOA
        "UP",      # \x1b[5~ (PageUp)
        "DOWN",    # \x1b[6~ (PageDown)
        "IGNORE",  # \x1b[15~ (F5, trailing 5~ must not trigger '5')
        "UP",      # \x1b[1;2A (Shift+Up)
        "UP",      # SGR scroll up
        "DOWN",    # SGR scroll down
        "IGNORE",  # X10 mouse
        "IGNORE",  # Alt+x
        "ENTER",   # \n
        "c",       # 'c'
    ]


def test_tui_ascii_banner_and_scroll_parity():
    for tui in (UNIX_TUI, WIN_TUI):
        text = tui.read_text(encoding="utf-8")
        assert r"|  _/| (_) | |__  \ V /| |\/| | _||   /" in text
    win_text = WIN_TUI.read_text(encoding="utf-8")
    assert "PageUp" in win_text
    assert "PageDown" in win_text
    unix_text = UNIX_TUI.read_text(encoding="utf-8")
    assert "stty -echo" in unix_text
    assert "_tui_read_key" in unix_text



def test_launchers_have_no_leftover_ui_choice():
    """The former classic/beta switch is gone: launchers always open the single web UI."""
    for path in (UNIX_TUI, WIN_TUI):
        text = path.read_text(encoding="utf-8")
        for gone in ("polymer_ui", "/beta", "--beta", "--classic"):
            assert gone not in text, f"{gone} still in {path.name}"
    # Windows PowerShell 5.1 reads BOM-less scripts as ANSI: keep the launcher ASCII-only.
    WIN_TUI.read_text(encoding="utf-8").encode("ascii")


def test_unix_handle_web_open_folder_and_security(tmp_path):
    """handle_web_open_folder resolves input/output/config safely and writes an ack."""
    fake_repo = tmp_path / "repo"
    (fake_repo / "data" / "input" / "scene_dir").mkdir(parents=True)
    (fake_repo / "data" / "output").mkdir(parents=True)
    (fake_repo / "data" / "config").mkdir(parents=True)
    req_file = fake_repo / "data" / "config" / ".polymer_open_folder_request"
    ack_file = fake_repo / "data" / "config" / ".polymer_open_folder_ack"
    opened_log = tmp_path / "opened.txt"

    req_file.write_text('{"id":"req123","kind":"input","sub":"scene_dir"}\n', encoding="utf-8")
    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"
OPEN_FOLDER_REQ_FILE="{req_file}"
OPEN_FOLDER_ACK_FILE="{ack_file}"
_open_host_folder() {{
  printf '%s\\n' "$1" >> "{opened_log}"
  return 0
}}
handle_web_open_folder
"""
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert not req_file.exists()
    assert opened_log.read_text(encoding="utf-8").strip() == str(fake_repo / "data" / "input" / "scene_dir")
    assert '"id":"req123","ok":true' in ack_file.read_text(encoding="utf-8")

    # Traversal attempt in sub must be rejected without calling _open_host_folder.
    ack_file.unlink()
    req_file.write_text('{"id":"req999","kind":"input","sub":"../config"}\n', encoding="utf-8")
    res2 = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res2.returncode == 0, res2.stderr
    assert '"id":"req999","ok":false,"error":"invalid_sub"' in ack_file.read_text(encoding="utf-8")
    assert len(opened_log.read_text(encoding="utf-8").splitlines()) == 1


def test_docker_compose_and_entrypoint_dns_configuration():
    compose = (ROOT / "docker" / "docker-compose.yml").read_text(encoding="utf-8")
    assert "POLYMER_DNS" in compose
    assert "8.8.8.8" not in [ln.strip().lstrip("- ").strip() for ln in compose.splitlines() if not ln.strip().startswith("#")]
    entry = (ROOT / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
    assert "configure_dns" in entry


def test_tui_logs_follow_execution_logs():
    for tui in (UNIX_TUI, WIN_TUI):
        text = tui.read_text(encoding="utf-8")
        assert "/data/output/_run" in text
        assert "docker compose" in text
    res = subprocess.run(
        ["bash", "-c", f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; printf "%s" "$_LIVE_JOB_LOG_PY" | python3 -c "import ast, sys; ast.parse(sys.stdin.read())"'],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr


def test_shell_scripts_use_portable_mktemp_templates():
    """Avoid BSD-only `mktemp -t prefix` (without XXXXXX) which fails on GNU/Linux."""
    for script in (UNIX_TUI, UNIX_INSTALL):
        text = script.read_text(encoding="utf-8")
        assert "mktemp -t " not in text, f"Non-portable mktemp -t in {script}"
        assert "mktemp -d -t " not in text, f"Non-portable mktemp -d -t in {script}"


def test_dockerfile_cli_wrapper_uses_earthdata_runtime_env():
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert "run_with_earthdata" in dockerfile


def test_dockerfile_gui_version_arg_does_not_invalidate_conda_layers():
    """ARG POLYMER_GUI_VERSION must appear only after COPY --from=builder so version bumps stay fast."""
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    copy_builder_idx = dockerfile.rindex("COPY --from=builder")
    arg_indices = [
        idx for idx in range(len(dockerfile))
        if dockerfile.startswith("ARG POLYMER_GUI_VERSION", idx)
    ]
    assert arg_indices, "ARG POLYMER_GUI_VERSION missing from Dockerfile"
    assert all(idx > copy_builder_idx for idx in arg_indices), (
        "ARG POLYMER_GUI_VERSION placed before COPY --from=builder invalidates the 3 GB conda build cache"
    )
    for tui in (UNIX_TUI, WIN_TUI):
        assert "docker builder prune" in tui.read_text(encoding="utf-8")


def test_launchers_expose_update_command_and_tui_entry():
    for tui in (UNIX_TUI, WIN_TUI):
        text = tui.read_text(encoding="utf-8")
        assert "update" in text.lower()
        assert "aggiorna" in text.lower()
        assert "releases/latest" in text
    win_text = WIN_TUI.read_text(encoding="utf-8")
    assert "Do-Update" in win_text
    assert "Invoke-GitUpdate" in win_text
    assert "Invoke-ZipUpdate" in win_text
    unix_text = UNIX_TUI.read_text(encoding="utf-8")
    assert "do_update" in unix_text
    assert "_apply_git_update" in unix_text
    assert "_apply_zip_update" in unix_text


def test_unix_tui_box_with_update_notice_uniform_width():
    """TUI box remains perfectly aligned when an update notice is shown."""
    for lang in ("en", "it"):
        cmd = (
            f'POLYMER_TUI_LANG={lang} bash -c \''
            f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
            f'TUI_DOCKER_INSTALLED=1 TUI_DOCKER_OK=1 TUI_RUNNING=1 '
            f'TUI_STATS="123.4MiB / 7.77GiB (1.55%)"; '
            f'TUI_UPDATE_AVAIL="0.3.0"; '
            f'tui_draw 0\''
        )
        res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        box_lines = [
            ln.replace("\x1b[H", "").replace("\x1b[K", "").replace("\x1b[J", "").replace("\x1b[?2026h", "").replace("\x1b[?2026l", "")
            for ln in res.stdout.splitlines()
            if ln.strip() and any(ch in ln for ch in ("╭", "│", "├", "╰"))
        ]
        widths = {len(ln) for ln in box_lines}
        assert len(widths) == 1, f"Misaligned TUI box with update ({lang}): {[(len(l), l) for l in box_lines]}"
        assert any("0.3.0" in ln for ln in box_lines)


def test_unix_semver_and_cached_update_detection(tmp_path):
    """_semver_gt compares versions properly and _refresh_cached_update reads cache safely."""
    cache = tmp_path / ".polymer_update_cache.json"
    cache.write_text('{"latest_version":"0.10.0"}', encoding="utf-8")
    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
VERSION="0.2.0"
UPDATE_CACHE_FILE="{cache}"
_refresh_cached_update
echo "AVAIL=$TUI_UPDATE_AVAIL"
if _semver_gt "v0.10.0" "0.2.0"; then echo "GT_OK"; fi
if _semver_gt "0.2.0" "0.2.0"; then echo "EQ_BAD"; else echo "EQ_OK"; fi
if _semver_gt "0.3.0" "dev"; then echo "DEV_BAD"; else echo "DEV_OK"; fi
"""
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert "AVAIL=0.10.0" in res.stdout
    assert "GT_OK" in res.stdout
    assert "EQ_OK" in res.stdout
    assert "DEV_OK" in res.stdout


def test_launchers_and_entrypoint_enforce_ram_and_disk_requirements(tmp_path):
    """Startup scripts check host RAM, Docker RAM (Desktop/Engine), and build disk space."""
    for path in (UNIX_TUI, WIN_TUI, ROOT / "docker" / "entrypoint.sh", ROOT / "docker" / "docker-compose.yml"):
        txt = path.read_text(encoding="utf-8")
        if path != ROOT / "docker" / "docker-compose.yml":
            assert "7400" in txt, f"Missing 8 GB RAM threshold in {path.name}"
    assert "POLYMER_HOST_RAM_MB" in (ROOT / "docker" / "docker-compose.yml").read_text(encoding="utf-8")

    # Verify Unix check_host_requirements & check_docker_requirements reject < 8 GB non-interactively
    # unless POLYMER_IGNORE_REQS=1, and accept >= 8 GB.
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    mock_docker = mock_bin / "docker"
    mock_docker.write_text(
        """#!/usr/bin/env bash
case "$1:$2" in
  info:--format)
    if [ "$3" = "{{.MemTotal}}" ]; then
      echo "${MOCK_DOCKER_MEM_BYTES:-4294967296}"
    elif [ "$3" = "{{.OperatingSystem}}" ]; then
      echo "Docker Desktop"
    fi
    exit 0
    ;;
  image:inspect) exit 0 ;;
esac
exit 0
""",
        encoding="utf-8",
    )
    mock_docker.chmod(0o755)

    def _run_req(fn_call: str, host_mb: str, docker_bytes: str, ignore: str = "0"):
        script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
detect_host_ram_mb() {{ echo "{host_mb}"; }}
{fn_call}
"""
        return subprocess.run(
            ["bash", "-c", script],
            env={
                "PATH": f"{mock_bin}:/usr/bin:/bin:/usr/local/bin",
                "POLYMER_TUI_LANG": "en",
                "MOCK_DOCKER_MEM_BYTES": docker_bytes,
                "POLYMER_IGNORE_REQS": ignore,
            },
            input="",
            capture_output=True,
            text=True,
        )

    # Host 4 GB -> rejected non-interactively, allowed with POLYMER_IGNORE_REQS=1
    bad_host = _run_req("check_host_requirements", "4096", "8589934592", "0")
    assert bad_host.returncode != 0
    assert "at least 8 GB" in bad_host.stdout
    ok_host_override = _run_req("check_host_requirements", "4096", "8589934592", "1")
    assert ok_host_override.returncode == 0

    # Host 16 GB -> accepted
    good_host = _run_req("check_host_requirements", "16384", "17179869184", "0")
    assert good_host.returncode == 0

    # Docker 4 GB -> rejected non-interactively; Docker ~8 GB (8164 MiB) -> accepted
    bad_docker = _run_req("check_docker_requirements auto", "16384", str(4096 * 1048576), "0")
    assert bad_docker.returncode != 0
    assert "at least 8 GB" in bad_docker.stdout
    good_docker = _run_req("check_docker_requirements auto", "16384", str(8164 * 1048576), "0")
    assert good_docker.returncode == 0


def test_build_hash_parity_and_sensitivity(tmp_path):
    """Python fast-path and pure-shell fallback compute identical CRLF-invariant build hashes."""
    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
compute_build_hashes
PY_D="$CURRENT_DEPS_HASH"; PY_B="$CURRENT_BUILD_HASH"
_compute_build_hashes_shell
SH_D="$CURRENT_DEPS_HASH"; SH_B="$CURRENT_BUILD_HASH"
printf "PY=%s:%s\\nSH=%s:%s\\n" "$PY_D" "$PY_B" "$SH_D" "$SH_B"
"""
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    lines = dict(ln.split("=", 1) for ln in res.stdout.strip().splitlines())
    assert lines["PY"] == lines["SH"]
    deps_h, build_h = lines["PY"].split(":")
    assert len(deps_h) == 16 and deps_h != "unknown"
    assert len(build_h) == 16 and build_h != "unknown"

    # Synthetic repo: editing VERSION/app changes BUILD_HASH only (light rebuild);
    # editing docker/environment.amd64.yml/polymer changes both DEPS_HASH and BUILD_HASH (full rebuild).
    fake = tmp_path / "fake_repo"
    (fake / "docker" / "app").mkdir(parents=True)
    (fake / "polymer").mkdir()
    (fake / "docker" / "Dockerfile").write_text(
        "FROM scratch\nRUN echo deps\nARG POLYMER_GUI_VERSION=dev\nCOPY docker/app/ /app/\nARG POLYMER_DEPS_HASH=unknown\n",
        encoding="utf-8",
    )
    (fake / "docker" / "environment.amd64.yml").write_text("name: polymer\n", encoding="utf-8")
    (fake / "polymer" / "main.py").write_text("x = 1\n", encoding="utf-8")
    (fake / "VERSION").write_text("0.3.3\n", encoding="utf-8")
    (fake / "docker" / "app" / "server.py").write_text("app = 1\n", encoding="utf-8")

    def _hashes_for(repo_dir: Path) -> tuple[str, str]:
        r = subprocess.run(
            [
                "bash",
                "-c",
                f'eval "$(sed -n \'1,/^# ---* Dispatch/p\' "{UNIX_TUI}")"; '
                f'REPO_ROOT="{repo_dir}"; compute_build_hashes; printf "%s:%s" "$CURRENT_DEPS_HASH" "$CURRENT_BUILD_HASH"',
            ],
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, r.stderr
        d, b = r.stdout.strip().split(":")
        return d, b

    d0, b0 = _hashes_for(fake)
    # CRLF rewrite must not alter either hash
    (fake / "VERSION").write_bytes(b"0.3.3\r\n")
    assert _hashes_for(fake) == (d0, b0)

    # App-only change -> DEPS_HASH unchanged, BUILD_HASH changed
    (fake / "VERSION").write_text("0.3.4\n", encoding="utf-8")
    d1, b1 = _hashes_for(fake)
    assert d1 == d0
    assert b1 != b0

    # Tail Dockerfile change after ARG POLYMER_DEPS_HASH -> DEPS_HASH unchanged, BUILD_HASH changed
    (fake / "docker" / "Dockerfile").write_text(
        "FROM scratch\nRUN echo deps\nARG POLYMER_GUI_VERSION=dev\nCOPY docker/app/ /app/\nARG POLYMER_DEPS_HASH=unknown\nENTRYPOINT [\"/entrypoint.sh\"]\n",
        encoding="utf-8",
    )
    d1b, b1b = _hashes_for(fake)
    assert d1b == d0
    assert b1b != b1

    # Dependency/upstream change -> DEPS_HASH and BUILD_HASH both change
    (fake / "docker" / "environment.amd64.yml").write_text("name: polymer\ndependencies: [numpy]\n", encoding="utf-8")
    d2, b2 = _hashes_for(fake)
    assert d2 != d0
    assert b2 != b1b


def test_preflight_disk_space_blocks_before_docker_and_before_build(tmp_path):
    """Verify disk space is checked BEFORE starting Docker/build, auto-prunes cache, and allows fast offline start."""
    fake_repo = tmp_path / "repo"
    (fake_repo / "docker" / "app").mkdir(parents=True)
    (fake_repo / "data" / "config").mkdir(parents=True)
    (fake_repo / "docker" / "Dockerfile").write_text(
        (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (fake_repo / "docker" / "docker-compose.yml").write_text("", encoding="utf-8")
    (fake_repo / "VERSION").write_text("0.3.3\n", encoding="utf-8")

    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    docker_log = tmp_path / "docker.log"
    pruned_flag = tmp_path / "pruned.flag"
    mock_docker = mock_bin / "docker"
    mock_docker.write_text(
        f"""#!/usr/bin/env bash
echo "DOCKER:$*" >> "{docker_log}"
case "$1:$2" in
  compose:version) exit 0 ;;
  info:*)
    if [ "$2" = "--format" ] && [ "$3" = "{{{{.MemTotal}}}}" ]; then
      echo "17179869184"
    elif [ "$2" = "--format" ] && [ "$3" = "{{{{.OperatingSystem}}}}" ]; then
      echo "Docker Desktop"
    fi
    exit "${{MOCK_DOCKER_DOWN:-0}}"
    ;;
  image:inspect)
    target="${{@: -1}}"
    if [ "$target" = "polymer-gui:local" ] && [ "${{MOCK_IMG_EXISTS:-1}}" = "0" ]; then
      exit 1
    fi
    if [ "$2" = "-f" ]; then
      case "$3" in
        *org.polymer.deps_hash*) echo "${{MOCK_IMG_DEPS:-}}" ;;
        *org.polymer.build_hash*) echo "${{MOCK_IMG_BUILD:-}}" ;;
        *Created*) echo "${{MOCK_IMG_CREATED:-}}" ;;
      esac
    fi
    exit 0
    ;;
  builder:prune)
    touch "{pruned_flag}"
    exit 0
    ;;
  run:--rm)
    kb="${{MOCK_VM_KB:-12582912}}"
    if [ -f "{pruned_flag}" ] && [ -n "${{MOCK_VM_KB_AFTER_PRUNE:-}}" ]; then
      kb="$MOCK_VM_KB_AFTER_PRUNE"
    fi
    printf "Filesystem 1024-blocks Used Available Capacity Mounted\\noverlay 67108864 1000000 %s 50%% /\\n" "$kb"
    exit 0
    ;;
  inspect:-f)
    case "$3" in
      *Health.Status*) echo "healthy" ;;
      *State.Running*) echo "${{MOCK_CONT_RUNNING:-false}}" ;;
    esac
    exit 0
    ;;
esac
exit 0
""",
        encoding="utf-8",
    )
    mock_docker.chmod(0o755)

    def _run_do_start(force_arg: str, host_disk_mb: int, extra_env: dict[str, str] | None = None):
        script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"
cd "$REPO_ROOT"
detect_host_ram_mb() {{ echo "16384"; }}
detect_docker_host_free_mb() {{ echo "{host_disk_mb}"; }}
detect_data_free_mb() {{ echo "{host_disk_mb}"; }}
open_browser() {{ :; }}
_is_port_bound_on_host() {{ return 1; }}
do_start "{force_arg}"
"""
        env = {
            "PATH": f"{mock_bin}:/usr/bin:/bin:/usr/local/bin",
            "POLYMER_TUI_LANG": "it",
        }
        if extra_env:
            env.update(extra_env)
        return subprocess.run(["bash", "-c", script], env=env, input="", capture_output=True, text=True)

    # 1) Pre-Docker host disk check: when rebuild is needed and host disk only has 3 GB (< 8 GB),
    #    do_start aborts BEFORE even invoking docker!
    res_low_host = _run_do_start("always", 3072, {"MOCK_DOCKER_DOWN": "1"})
    assert res_low_host.returncode != 0
    assert "Spazio su disco insufficiente" in res_low_host.stdout
    assert not docker_log.exists() or "compose" not in docker_log.read_text(encoding="utf-8")

    # 2) Docker VM disk check: host has 25 GB, but Docker VM has 4 GB and pruning still leaves 4.5 GB (< 8 GB) -> blocked BEFORE build!
    if docker_log.exists():
        docker_log.unlink()
    if pruned_flag.exists():
        pruned_flag.unlink()
    res_low_vm = _run_do_start(
        "auto",
        25600,
        {
            "MOCK_IMG_EXISTS": "0",
            "MOCK_VM_KB": str(4096 * 1024),
            "MOCK_VM_KB_AFTER_PRUNE": str(4608 * 1024),
        },
    )
    assert res_low_vm.returncode != 0
    assert pruned_flag.exists(), "Expected automatic build cache prune when Docker storage is low"
    assert "Lo storage Docker ha solo" in res_low_vm.stdout
    logged = docker_log.read_text(encoding="utf-8")
    assert " build" not in logged, f"Build should not have started with insufficient VM disk: {logged}"

    # 3) Docker VM initially tight (5 GB), pruning frees up to 10 GB (>= 8 GB) -> build proceeds and succeeds!
    docker_log.unlink()
    pruned_flag.unlink()
    res_prune_ok = _run_do_start(
        "auto",
        25600,
        {
            "MOCK_IMG_EXISTS": "0",
            "MOCK_VM_KB": str(5120 * 1024),
            "MOCK_VM_KB_AFTER_PRUNE": str(10240 * 1024),
        },
    )
    assert res_prune_ok.returncode == 0, res_prune_ok.stdout + res_prune_ok.stderr
    assert res_prune_ok.stdout.count("Spazio disco host per") == 1
    logged_ok = docker_log.read_text(encoding="utf-8")
    assert " build" in logged_ok
    assert "up -d --force-recreate" in logged_ok
    assert (fake_repo / "data" / "config" / ".polymer_last_build_hash").is_file()

    # 4) Fast offline start when image hashes match: no pull and no build!
    saved = dict(
        ln.split("=", 1)
        for ln in (fake_repo / "data" / "config" / ".polymer_last_build_hash").read_text(encoding="utf-8").splitlines()
        if "=" in ln
    )
    docker_log.unlink()
    res_fast = _run_do_start(
        "auto",
        25600,
        {
            "MOCK_IMG_EXISTS": "1",
            "MOCK_IMG_DEPS": saved["DEPS_HASH"],
            "MOCK_IMG_BUILD": saved["BUILD_HASH"],
        },
    )
    assert res_fast.returncode == 0, res_fast.stdout + res_fast.stderr
    logged_fast = docker_log.read_text(encoding="utf-8")
    assert "pull " not in logged_fast
    assert " build" not in logged_fast
    assert "up -d" in logged_fast


def test_tui_box_uniform_width_across_all_image_disk_states():
    """TUI main screen keeps uniform 70-char box width across all rebuild modes and disk states."""
    for lang in ("en", "it"):
        for mode, disk_mb in (
            ("none", "30720"),
            ("none", "1024"),
            ("light", "20480"),
            ("light", "800"),
            ("missing", "25600"),
            ("full", "4096"),
        ):
            cmd = (
                f'POLYMER_TUI_LANG={lang} bash -c \''
                f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
                f'TUI_DOCKER_INSTALLED=1 TUI_DOCKER_OK=1 TUI_RUNNING=0 '
                f'TUI_REBUILD_MODE="{mode}" TUI_FREE_DISK_MB="{disk_mb}"; '
                f'tui_draw 3\''
            )
            res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            box_lines = [
                ln.replace("\x1b[H", "").replace("\x1b[K", "").replace("\x1b[J", "").replace("\x1b[?2026h", "").replace("\x1b[?2026l", "")
                for ln in res.stdout.splitlines()
                if ln.strip() and any(ch in ln for ch in ("╭", "│", "├", "╰"))
            ]
            widths = {len(ln) for ln in box_lines}
            assert widths == {70}, f"Misaligned TUI ({lang}, {mode}, {disk_mb}): {[(len(l), l) for l in box_lines]}"


def test_check_command_and_cross_platform_preflight_parity():
    """Verify 'check' subcommand, Home/End key tokens, and Windows/Installer disk preflight parity."""
    for lang in ("en", "it"):
        res = subprocess.run(
            ["bash", str(UNIX_TUI), "check"],
            env={"PATH": "/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": lang},
            capture_output=True,
            text=True,
        )
        # May return 0 or 1 depending on whether Docker is installed in PATH, but must print full report
        assert "Polymer Docker" in res.stdout
        assert ("Host RAM" in res.stdout) or ("RAM computer" in res.stdout)
        assert ("Build Status" in res.stdout) or ("Stato build" in res.stdout)

    # Home / End sequences in _tui_read_key
    key_res = subprocess.run(
        [
            "bash",
            "-c",
            f'eval "$(sed -n "1,/^# ---* Dispatch/p" "{UNIX_TUI}")"; '
            f'while _tui_read_key; do printf "TOK=%s\\n" "$TUI_KEY_TOKEN"; done',
        ],
        input=b"\x1b[H\x1b[F",
        capture_output=True,
        timeout=5,
    )
    assert key_res.returncode == 0
    assert key_res.stdout.decode("utf-8").splitlines() == ["TOK=HOME", "TOK=END"]

    win_text = WIN_TUI.read_text(encoding="utf-8")
    for expected in (
        "function Get-BuildHashes",
        "function Get-RebuildMode",
        "function Get-AnticipatedRebuildBeforeDocker",
        "function Test-HostDiskSpace",
        "function Test-DockerBuildSpace",
        "function Do-Check",
        "POLYMER_DEPS_HASH",
        "POLYMER_BUILD_HASH",
        "POLYMER_PORT",
        "Image / Disk  ",
        "Immagine/Disco",
    ):
        assert expected in win_text, f"Missing in polymer-tui.ps1: {expected}"

    assert "_check_install_disk_space" in UNIX_INSTALL.read_text(encoding="utf-8")
    assert "AvailableFreeSpace" in WIN_INSTALL.read_text(encoding="utf-8")


def test_tui_option_4_clean_rebuild_purges_polymer_builds_before_rebuild(tmp_path):
    """TUI option 4 removes all Polymer containers/images/build-cache BEFORE rebuilding and starting GUI."""
    fake_repo = tmp_path / "repo"
    (fake_repo / "docker" / "app").mkdir(parents=True)
    (fake_repo / "data" / "config").mkdir(parents=True)
    (fake_repo / "docker" / "Dockerfile").write_text(
        (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (fake_repo / "docker" / "docker-compose.yml").write_text("", encoding="utf-8")
    (fake_repo / "VERSION").write_text("0.4.0\n", encoding="utf-8")
    hash_cache = fake_repo / "data" / "config" / ".polymer_last_build_hash"
    hash_cache.write_text("DEPS_HASH=olddeps\nBUILD_HASH=oldbuild\nVERSION=0.3.6\n", encoding="utf-8")

    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "img_polymer_local").write_text("1", encoding="utf-8")
    (state_dir / "img_polymer_old").write_text("1", encoding="utf-8")
    (state_dir / "img_polymer_lbl").write_text("1", encoding="utf-8")
    (state_dir / "cont_polymer").write_text("1", encoding="utf-8")
    (state_dir / "cont_run").write_text("1", encoding="utf-8")
    (state_dir / "cache_present").write_text("1", encoding="utf-8")

    docker_log = tmp_path / "docker.log"
    browser_log = tmp_path / "browser.log"
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    mock_docker = mock_bin / "docker"
    mock_docker.write_text(
        f"""#!/usr/bin/env bash
set -euo pipefail
echo "DOCKER:$*" >> "{docker_log}"
STATE="{state_dir}"

case "${{1:-}}:${{2:-}}" in
  compose:version)
    exit 0
    ;;
  info:*)
    if [ "${{2:-}}" = "--format" ] && [ "${{3:-}}" = "{{{{.MemTotal}}}}" ]; then
      echo "17179869184"
    elif [ "${{2:-}}" = "--format" ] && [ "${{3:-}}" = "{{{{.OperatingSystem}}}}" ]; then
      echo "Docker Desktop"
    fi
    exit 0
    ;;
  image:ls)
    shift 2
    fmt=""
    flt=""
    while [ "$#" -gt 0 ]; do
      case "$1" in
        --format) fmt="$2"; shift 2 ;;
        --filter) flt="$2"; shift 2 ;;
        -a|-q|-aq) shift ;;
        *) shift ;;
      esac
    done
    if [ -n "$fmt" ]; then
      [ -f "$STATE/img_polymer_local" ] && echo "img_local_id polymer-gui"
      [ -f "$STATE/img_polymer_old" ] && echo "img_old_id polymer-gui"
      echo "img_unrelated postgres"
    elif [ "$flt" = "label=org.polymer.build_hash" ]; then
      [ -f "$STATE/img_polymer_local" ] && echo "img_local_id"
      [ -f "$STATE/img_polymer_lbl" ] && echo "img_lbl_id"
    elif [ "$flt" = "label=org.polymer.deps_hash" ]; then
      [ -f "$STATE/img_polymer_local" ] && echo "img_local_id"
    fi
    exit 0
    ;;
  image:inspect)
    tgt="${{@: -1}}"
    case "$tgt" in
      polymer-gui:local|img_local_id)
        [ -f "$STATE/img_polymer_local" ] || exit 1
        ;;
      img_old_id)
        [ -f "$STATE/img_polymer_old" ] || exit 1
        ;;
      img_lbl_id)
        [ -f "$STATE/img_polymer_lbl" ] || exit 1
        ;;
      mambaorg/micromamba:*)
        exit 0
        ;;
      *)
        exit 1
        ;;
    esac
    exit 0
    ;;
  image:rm)
    for tok in "${{@:3}}"; do
      case "$tok" in
        -f) ;;
        polymer-gui:local|img_local_id) rm -f "$STATE/img_polymer_local" ;;
        img_old_id) rm -f "$STATE/img_polymer_old" ;;
        img_lbl_id) rm -f "$STATE/img_polymer_lbl" ;;
      esac
    done
    exit 0
    ;;
  image:prune)
    rm -f "$STATE/img_polymer_dangling"
    exit 0
    ;;
  ps:*)
    flt=""
    prev=""
    for tok in "$@"; do
      if [ "$prev" = "--filter" ]; then flt="$tok"; fi
      prev="$tok"
    done
    case "$flt" in
      "name=^/?polymer-gui$")
        [ -f "$STATE/cont_polymer" ] && echo "cont_polymer_id"
        ;;
      "label=com.docker.compose.project=polymer")
        [ -f "$STATE/cont_polymer" ] && echo "cont_polymer_id"
        [ -f "$STATE/cont_run" ] && echo "cont_run_id"
        ;;
      "ancestor=polymer-gui:local"|"ancestor=img_local_id")
        [ -f "$STATE/cont_polymer" ] && echo "cont_polymer_id"
        ;;
      "ancestor=img_old_id")
        [ -f "$STATE/cont_run" ] && echo "cont_run_id"
        ;;
    esac
    exit 0
    ;;
  rm:*)
    for tok in "${{@:2}}"; do
      case "$tok" in
        -f) ;;
        cont_polymer_id) rm -f "$STATE/cont_polymer" ;;
        cont_run_id) rm -f "$STATE/cont_run" ;;
      esac
    done
    exit 0
    ;;
  builder:prune)
    rm -f "$STATE/cache_present"
    echo "Total reclaimed space: 6.42GB"
    exit 0
    ;;
  run:--rm)
    if [ -f "$STATE/cache_present" ]; then
      kb="$((4096 * 1024))"
    else
      kb="$((15360 * 1024))"
    fi
    printf "Filesystem 1024-blocks Used Available Capacity Mounted\\noverlay 67108864 1000000 %s 50%% /\\n" "$kb"
    exit 0
    ;;
  inspect:-f)
    case "${{3:-}}" in
      *Health.Status*) echo "healthy" ;;
      *State.Running*)
        if [ -f "$STATE/cont_polymer" ] && [ "${{MOCK_CONT_BUILT:-0}}" = "0" ]; then
          echo "true"
        elif [ -f "$STATE/cont_restarted" ]; then
          echo "true"
        else
          echo "false"
        fi
        ;;
    esac
    exit 0
    ;;
  compose:*)
    if printf '%s\\n' "$*" | grep -q " down"; then
      rm -f "$STATE/cont_polymer"
    elif printf '%s\\n' "$*" | grep -q " build"; then
      touch "$STATE/img_polymer_local"
    elif printf '%s\\n' "$*" | grep -q " up "; then
      touch "$STATE/cont_restarted"
    fi
    exit 0
    ;;
esac
exit 0
""",
        encoding="utf-8",
    )
    mock_docker.chmod(0o755)

    # Host starts with 4 GB free while stale Polymer cache exists, then frees up to 15 GB once purged.
    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"
cd "$REPO_ROOT"
detect_host_ram_mb() {{ echo "16384"; }}
detect_docker_host_free_mb() {{
  if [ -f "{state_dir}/cache_present" ]; then
    echo "4096"
  else
    echo "15360"
  fi
}}
detect_data_free_mb() {{ echo "15360"; }}
_active_jobs_running() {{ return 1; }}
open_browser() {{ echo "OPENED" >> "{browser_log}"; }}
_is_port_bound_on_host() {{ return 1; }}
tui_run_action 3
"""
    res = subprocess.run(
        ["bash", "-c", script],
        env={"PATH": f"{mock_bin}:/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": "it"},
        input="",
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "Eliminazione build Docker esistenti di Polymer" in res.stdout
    assert "liberati 6.42GB" in res.stdout
    assert "Ricostruzione completa da zero dell'immagine Docker (--no-cache" in res.stdout
    assert browser_log.read_text(encoding="utf-8").strip() == "OPENED"
    assert hash_cache.is_file()
    assert "oldbuild" not in hash_cache.read_text(encoding="utf-8")

    # All old Polymer artifacts must have been removed before build started; unrelated images untouched.
    assert not (state_dir / "img_polymer_old").exists()
    assert not (state_dir / "img_polymer_lbl").exists()
    assert not (state_dir / "cont_run").exists()
    assert not (state_dir / "cache_present").exists()

    log_lines = docker_log.read_text(encoding="utf-8").splitlines()
    down_idx = next(i for i, ln in enumerate(log_lines) if "compose " in ln and " down --remove-orphans" in ln)
    rm_cont_idx = next(i for i, ln in enumerate(log_lines) if ln.startswith("DOCKER:rm -f "))
    prune_idx = next(i for i, ln in enumerate(log_lines) if ln == "DOCKER:builder prune -af")
    build_idx = next(i for i, ln in enumerate(log_lines) if "compose " in ln and " build --no-cache" in ln)
    up_idx = next(i for i, ln in enumerate(log_lines) if "compose " in ln and " up -d --force-recreate" in ln)

    assert down_idx < rm_cont_idx < prune_idx < build_idx < up_idx
    assert not any(" down " in ln and (" -v" in ln or "--volumes" in ln) for ln in log_lines)
    assert not any("img_unrelated" in ln or "postgres" in ln for ln in log_lines if "rm" in ln)
    assert not any("mambaorg/micromamba" in ln for ln in log_lines if "image rm" in ln)
    assert not (state_dir / "cont_polymer").exists()
    assert "cont_run_id" in log_lines[rm_cont_idx]
    assert any("image rm -f polymer-gui:local" in ln for ln in log_lines[:build_idx])
    assert any("image rm -f img_old_id" in ln for ln in log_lines[:build_idx])
    assert any("image rm -f img_lbl_id" in ln for ln in log_lines[:build_idx])

    # Safety check: if active jobs are running and user declines interrupting them, nothing is deleted.
    docker_log.unlink()
    (state_dir / "img_polymer_old").write_text("1", encoding="utf-8")
    (state_dir / "cont_polymer").write_text("1", encoding="utf-8")
    (state_dir / "cache_present").write_text("1", encoding="utf-8")
    abort_script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"
cd "$REPO_ROOT"
detect_host_ram_mb() {{ echo "16384"; }}
container_running() {{ return 0; }}
_confirm_interrupt_active_jobs() {{ return 1; }}
do_start clean
"""
    res_abort = subprocess.run(
        ["bash", "-c", abort_script],
        env={"PATH": f"{mock_bin}:/usr/bin:/bin:/usr/local/bin", "POLYMER_TUI_LANG": "en"},
        input="",
        capture_output=True,
        text=True,
    )
    assert res_abort.returncode != 0
    assert (state_dir / "img_polymer_old").exists()
    assert (state_dir / "cache_present").exists()
    abort_logs = docker_log.read_text(encoding="utf-8") if docker_log.exists() else ""
    assert "builder prune" not in abort_logs
    assert "image rm" not in abort_logs

    # Windows launcher parity checks for clean rebuild purge
    win_text = WIN_TUI.read_text(encoding="utf-8")
    for expected in (
        "function Remove-PolymerDockerBuilds",
        'Do-Start "clean"',
        "down --remove-orphans",
        "org.polymer.build_hash",
        "org.polymer.deps_hash",
        "docker builder prune -af",
        "Clean rebuild image and start",
        "Ricostruisci immagine da zero e avvia",
    ):
        assert expected in win_text, f"Missing in polymer-tui.ps1: {expected}"


def test_windows_tui_critical_hardening():
    win_text = WIN_TUI.read_text(encoding="utf-8")
    install_ps1 = WIN_INSTALL.read_text(encoding="utf-8")
    install_bat = WIN_INSTALL_BAT.read_text(encoding="utf-8")

    # C5: Interactive TUI action wrappers must not capture stdout (breaks docker exec -it TTY),
    # and status dispatch must check Do-Status return value without discarding output.
    assert "$cont = Invoke-TuiAction" not in win_text
    assert "$null = Invoke-TuiAction" not in win_text
    assert "$cont = Invoke-CliTuiAction" not in win_text
    assert "$null = Invoke-CliTuiAction" not in win_text
    assert "$null = Do-Status" not in win_text
    assert "if (-not (Do-Status))" in win_text
    assert "$Script:TuiShouldExit" in win_text
    assert "$Script:CliTuiShouldExit" in win_text
    assert "& docker compose @cArgs build @buildFlags | Out-Host" in win_text
    assert "& docker compose @cArgs up -d --force-recreate | Out-Host" in win_text
    assert "& docker compose @cArgs down | Out-Host" in win_text
    assert "& docker pull $BaseImage | Out-Host" in win_text

    # C6: Interactive log tailing must use a pure-C# pump (no PowerShell ScriptBlock on ThreadPool).
    assert "public sealed class PolymerLogPump" in win_text
    assert "[System.Diagnostics.DataReceivedEventHandler]{" not in win_text
    assert "StandardOutputEncoding = [System.Text.Encoding]::UTF8" in win_text

    # C7: Label inspection must avoid embedded double quotes inside Go template args on PS 5.1.
    assert "'{{json .Config.Labels}}'" in win_text
    assert '{{index .Config.Labels "org.polymer.deps_hash"}}' not in win_text
    assert '{{index .Config.Labels "org.polymer.build_hash"}}' not in win_text

    # C8: TLS 1.2 must be enabled via -bor (preserving TLS 1.3) in all Windows downloaders.
    for script_name, content in (
        ("polymer-tui.ps1", win_text),
        ("install-Windows.ps1", install_ps1),
        ("install-Windows.bat", install_bat),
    ):
        assert "-bor [Net.SecurityProtocolType]::Tls12" in content, f"Missing -bor TLS 1.2 in {script_name}"
        assert "SecurityProtocol = [Net.SecurityProtocolType]::Tls12\n" not in content, (
            f"Direct SecurityProtocol overwrite disables TLS 1.3 in {script_name}"
        )


def test_dockerignore_copies_are_identical_and_recursive():
    text = (ROOT / "docker" / "Dockerfile.dockerignore").read_text(encoding="utf-8")
    assert (ROOT / ".dockerignore").read_text(encoding="utf-8") == text
    for pattern in ("data/", "**/*.so", "**/__pycache__/", "**/*.pyc"):
        assert pattern in text.splitlines()


def test_entrypoint_dns_keeps_search_lines_and_rejects_non_addresses(tmp_path):
    entry = (ROOT / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
    func = entry[entry.index("configure_dns() {"):entry.index("configure_dns || true")]
    resolv = tmp_path / "resolv.conf"
    resolv.write_text("nameserver 10.0.0.1\nsearch example.lan\noptions ndots:2\n")
    script = "set -euo pipefail\n" + func.replace("/etc/resolv.conf", str(resolv)) + "configure_dns\n"
    env = dict(os.environ, POLYMER_DNS="9.9.9.9, cafe,*,2620:fe::fe")
    subprocess.run(["bash", "-c", script], env=env, check=True, cwd=tmp_path, capture_output=True)
    assert resolv.read_text().splitlines() == [
        "nameserver 9.9.9.9", "nameserver 2620:fe::fe", "search example.lan", "options ndots:2",
    ]


def test_old_launcher_names_forward_to_the_new_ones():
    # One release only: updates from 0.4.x still call the old names.
    for old, new in (
        ("start-polymer.command", "start-polymer-macOS-Linux.command"),
        ("start-polymer.bat", "start-polymer-Windows.bat"),
        ("start-polymer.ps1", "start-polymer-Windows.ps1"),
    ):
        raw = (ROOT / old).read_bytes()
        assert new.encode() in raw and raw.isascii()
        assert (b"\r\n" in raw) == (not old.endswith(".command"))
    assert os.access(ROOT / "start-polymer.command", os.X_OK) or os.name == "nt"


def test_windows_update_can_always_go_back():
    text = (ROOT / "docker" / "launchers" / "polymer-tui.ps1").read_text(encoding="utf-8")

    def body(name):
        start = text.index(f"function {name} {{")
        return text[start:text.index("\n}", start)]

    git_back = body("Restore-GitRevision")
    assert git_back.index("$LASTEXITCODE -ne 0") < git_back.index("reset --hard")
    assert "reset --hard" not in body("Invoke-GitUpdate")
    zip_update = body("Invoke-ZipUpdate")
    assert zip_update.count("Restore-UpdateBackup $backupDir") == 2
    assert "if (-not $keepBackup) { Remove-Item" in zip_update
    # Stopping or asking for the status must not start Docker Desktop.
    assert "Ensure-Docker" not in body("Do-Stop") + body("Do-Status")


def test_unix_folder_rules_and_dirs_env(tmp_path):
    fake_repo = tmp_path / "repo"
    (fake_repo / "data" / "config").mkdir(parents=True)
    (fake_repo / "data" / "config" / "dirs.env").write_text(
        "POLYMER_INPUT_DIR=/old\nPOLYMER_PORT=8502\nPOLYMER_OUTPUT_DIR=\n", encoding="utf-8"
    )
    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"; cd "$REPO_ROOT"
_resolve_host_dirs; echo "rc=$? $HOST_INPUT_DIR"
for p in /etc /private/tmp /srv/x "/home/a:b" /Users "C:/Windows/System32" "C:/" /home/me/data "D:/scene"; do
  if _validate_folder_path "$p" >/dev/null; then echo "ok $p"; else echo "no $p"; fi
done
_write_dirs_env /new/in /new/out; cat data/config/dirs.env
_write_dirs_env "" ""; cat data/config/dirs.env
_normalize_semver v1.2.3rc1; echo; _normalize_semver 1.2.3.4; echo
"""
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    out = res.stdout.splitlines()
    assert out[0] == "rc=0 /old"
    assert out[1:10] == [
        "no /etc", "no /private/tmp", "no /srv/x", "no /home/a:b", "no /Users",
        "no C:/Windows/System32", "no C:/", "ok /home/me/data", "ok D:/scene",
    ]
    rest = [ln for ln in out[10:] if not ln.startswith("#")]
    assert rest == [
        "POLYMER_INPUT_DIR=/new/in", "POLYMER_OUTPUT_DIR=/new/out", "POLYMER_PORT=8502",
        "POLYMER_PORT=8502", "1.2.3", "1.2.3",
    ]


@pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="needs a POSIX bash")
def test_unix_cli_path_mapping_prefers_the_most_specific_folder(tmp_path):
    """An output folder inside the input folder maps to /data/output, not /data/input/..."""
    fake_repo = tmp_path / "repo"
    (fake_repo / "data" / "config").mkdir(parents=True)
    outer = tmp_path / "scenes"
    (outer / "results").mkdir(parents=True)
    (fake_repo / "data" / "config" / "dirs.env").write_text(
        f"POLYMER_INPUT_DIR={outer}\nPOLYMER_OUTPUT_DIR={outer / 'results'}\n", encoding="utf-8"
    )
    script = f"""
eval "$(sed -n '1,/^# ---* Dispatch/p' "{UNIX_TUI}")"
REPO_ROOT="{fake_repo}"
echo "OUT=$(_map_container_path output "{outer}/results/a.nc")"
echo "IN=$(_map_container_path input "{outer}/scene.SEN3")"
HOST_OS=windows
echo "WIN=$(_canon_host_path /c/data/x)"
HOST_OS=wsl
wslpath() {{ return 1; }}
echo "WSL=$(_canon_host_path D:/data/x)"
"""
    res = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert "OUT=/data/output/a.nc\n" in res.stdout
    assert "IN=/data/input/scene.SEN3\n" in res.stdout
    assert "WIN=c:/data/x\n" in res.stdout
    assert "WSL=/mnt/d/data/x\n" in res.stdout


# In CI a missing pwsh is a failure, not a skip: nothing else checks these files there.
@pytest.mark.skipif(shutil.which("pwsh") is None and not os.environ.get("CI"), reason="PowerShell is not installed")
def test_powershell_scripts_parse():
    """Syntax check of every PowerShell script (GitHub's runners ship with pwsh)."""
    scripts = sorted(ROOT.glob("*.ps1")) + sorted(ROOT.glob("Install/*.ps1")) + sorted(ROOT.glob("docker/**/*.ps1"))
    assert scripts
    for script in scripts:
        check = (
            "$errors = $null; "
            f"$null = [System.Management.Automation.Language.Parser]::ParseFile('{script}', [ref]$null, [ref]$errors); "
            "if ($errors) { $errors | ForEach-Object { Write-Output \"$($_.Extent.StartLineNumber): $($_.Message)\" }; exit 1 }"
        )
        res = subprocess.run(["pwsh", "-NoProfile", "-Command", check], capture_output=True, text=True)
        assert res.returncode == 0, f"{script.name}: {res.stdout}{res.stderr}"


def test_both_launchers_agree_on_thresholds_commands_and_build_inputs():
    """The same numbers, command words and build files in the bash and PowerShell launchers."""
    unix = UNIX_TUI.read_text(encoding="utf-8")
    win = WIN_TUI.read_text(encoding="utf-8")

    def ps_name(shell_name):
        return "".join(part.capitalize() for part in shell_name.split("_"))

    for name in (
        "MIN_REQ_RAM_MB", "MIN_BUILD_NOCACHE_MB", "MIN_BUILD_FULL_MB", "MIN_BUILD_CACHED_MB",
        "MIN_BUILD_LIGHT_MB", "MIN_RUNTIME_DATA_MB", "WARN_RUNTIME_DATA_MB",
    ):
        value = re.search(rf"^{name}=(\d+)", unix, re.M).group(1)
        assert re.search(rf"^\$Script:{ps_name(name)} = {value}\b", win, re.M), name

    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    base = re.search(r'^BASE_IMAGE="([^"]+)"', unix, re.M).group(1)
    assert f'$BaseImage = "{base}"' in win and base in dockerfile

    dispatch = unix.split("Dispatch\n", 1)[1].split('case "$CMD" in', 1)[1]
    unix_words = {w for line in re.findall(r"^  ([^\s)]+)\)", dispatch, re.M) for w in line.split("|")}
    win_dispatch = win.split("switch ($Command.ToLower())", 1)[1]
    win_words = set(re.findall(r'^    "([^"]*)"\s+\{', win_dispatch, re.M))
    unix_words = {w.strip('"') for w in unix_words if w != "*"}
    assert unix_words == win_words, unix_words ^ win_words

    deps = '"docker/environment.amd64.yml", "docker/environment.arm64.yml", "meson.build", "makefile", "pyproject.toml"'
    assert deps in unix and deps in win


def test_release_waits_for_the_processing_tests():
    workflows = ROOT / ".github" / "workflows"
    release = (workflows / "release.yml").read_text(encoding="utf-8")
    science = (workflows / "science-tests.yml").read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/science-tests.yml" in release
    assert "needs: science" in release
    assert "workflow_call:" in science and "test_synthetic_sensors.py" in science
    assert "python -m polymer.get_auxdata" in science and "push: false" in science
