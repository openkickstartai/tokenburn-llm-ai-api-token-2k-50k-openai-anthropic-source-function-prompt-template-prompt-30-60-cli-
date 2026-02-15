"""TokenBurn CLI — LLM cost attribution reports & optimization."""
import click
from rich.console import Console
from rich.table import Table

from tokenburn import TokenBurn

console = Console()


@click.group()
@click.version_option("0.1.0")
def cli():
    """🔥 TokenBurn — Track & cut your LLM API costs by 30-60%."""


@cli.command()
@click.option("--db", default="tokenburn.duckdb", help="DuckDB database path")
@click.option("--by", default="function_name",
              type=click.Choice(["function_name", "source_file", "model", "prompt_hash"]))
@click.option("--limit", default=20, type=int)
def report(db, by, limit):
    """Show cost breakdown report."""
    tb = TokenBurn(db_path=db)
    df = tb.report(group_by=by, limit=limit)
    if df.empty:
        console.print("[yellow]No data yet. Instrument your code with tb.record() first.[/]")
        return
    table = Table(title=f"🔥 TokenBurn Cost Report (by {by})")
    for col in df.columns:
        table.add_column(str(col))
    for _, row in df.iterrows():
        vals = [f"${row[c]:.4f}" if "cost" in str(c) else str(row[c]) for c in df.columns]
        table.add_row(*vals)
    console.print(table)
    console.print(f"\n💰 Total spent: [bold red]${tb.total_spent():.4f}[/]")


@cli.command()
@click.option("--db", default="tokenburn.duckdb")
def optimize(db):
    """Get cost optimization recommendations."""
    tb = TokenBurn(db_path=db)
    recs = tb.optimize()
    if not recs:
        console.print("[green]✅ No optimizations found — already efficient![/]")
        return
    console.print("[bold]💡 Optimization Recommendations:[/]\n")
    for r in recs:
        if r["type"] == "model_downgrade":
            console.print(
                f"  ⬇️  Downgrade [cyan]{r['model']}[/] → [green]{r['alternative']}[/]: "
                f"~{r['savings_pct']}% savings (${r['current_cost']} current)"
            )
        elif r["type"] == "semantic_cache":
            console.print(
                f"  💾  Cache [cyan]{r['duplicate_groups']}[/] duplicate prompt patterns: "
                f"save [green]${r['cacheable_savings']}[/]"
            )


@cli.command()
@click.option("--db", default="tokenburn.duckdb")
def status(db):
    """Show quick spending summary."""
    tb = TokenBurn(db_path=db)
    total = tb.total_spent()
    count = tb.db.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
    models = tb.db.execute("SELECT COUNT(DISTINCT model) FROM calls").fetchone()[0]
    console.print(f"📊 Total calls: [cyan]{count}[/]  |  Models: [cyan]{models}[/]")
    color = "red" if total > 100 else "yellow" if total > 10 else "green"
    console.print(f"💰 Total spent: [bold {color}]${total:.4f}[/]")


if __name__ == "__main__":
    cli()
