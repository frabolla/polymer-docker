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
