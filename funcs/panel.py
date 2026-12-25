import time
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.prompt import IntPrompt


def menu(username):
    console = Console()
    console.print()
    console.print(Panel(
        f"[bold cyan]uf[/] — TikTok Mass Unfollow\n[dim]logged in as @{username}[/]",
        border_style="cyan",
    ))
    console.print()
    console.print("[bold white]Choose a mode:[/]")
    console.print()
    console.print("  [bold green]1[/]  Unfollow everyone")
    console.print("  [bold yellow]2[/]  Unfollow everyone [bold]except[/] users in [cyan]users.txt[/]")
    console.print("  [bold magenta]3[/]  Unfollow everyone [bold]except[/] mutuals (they follow you back)")
    console.print()
    choice = IntPrompt.ask("[bold]Select", choices=["1", "2", "3"], default=1)
    return {1: "all", 2: "whitelist", 3: "friends"}[choice]


def _up(started):
    n = max(0, int(time.time()) - int(started or time.time()))
    return f"{n // 3600:02d}:{(n % 3600) // 60:02d}:{n % 60:02d}"


def progress_view(uf, events, started, username):
    now = int(time.time())
    head = Table.grid(expand=True)
    head.add_column(ratio=1)
    head.add_column(justify="right")
    head.add_row(f"[bold cyan]uf[/]  @{username}", f"up {_up(started)}")
    stats = Table.grid(expand=True)
    for _ in range(4):
        stats.add_column(ratio=1)
    total = len(uf.following) if uf else 0
    done = len(uf.done) if uf else 0
    skipped = len(uf.skipped) if uf else 0
    failed = len(uf.failed) if uf else 0
    stats.add_row(
        f"[bold]total:[/] {total}",
        f"[green]done:[/] {done}",
        f"[yellow]skip:[/] {skipped}",
        f"[red]fail:[/] {failed}",
    )
    feed = Table(expand=True, show_header=False, box=None, padding=(0, 1))
    feed.add_column("t", width=8, style="dim")
    feed.add_column("m")
    for e in (events or [])[-15:]:
        feed.add_row(e.get("t", ""), e.get("m", ""))
    if not events:
        feed.add_row("", "starting...")
    return Group(
        Panel(head, border_style="cyan"),
        Panel(stats, title="progress", border_style="magenta"),
        Panel(feed, title="events", border_style="blue"),
    )
