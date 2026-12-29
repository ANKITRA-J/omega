# Omega technical report

[Omega.pdf](Omega.pdf) is a 20-page author report with eight figures. The [claim index](AUDIT.md) links each page to the archived observations, assumptions and open checks. The [development disclosure](../AI_USE.md) describes agent assistance. There has been no independent peer review.

## Offline build

Use Python 3.11 or newer, ReportLab 4.4.10 and pypdf (tested with 6.21.4). Run from the repository root.

```sh
make -C paper
make -C paper check
```

The first command uses [the manuscript](text.md), the archived layout, an RTL trace and [five board plots](../docs/figures/). The second checks the [input hashes](sources.sha256), runs the [offline audit](audit.py), verifies page labels, bookmarks and citation targets, and rebuilds into a temporary directory for a byte comparison. To check the distributed PDF before replacing it, run the second command first. No network, board, simulator or physical design tools are required.

The audit can also run by itself with `python3 paper/audit.py`. It checks recorded results. For fresh simulation and proof runs see the [verification guide](../docs/competition.md) and [formal bounds](../formal/bounds/). The [hardware guide](../docs/arty.md) lists missing inputs for exact board replay. The [historical checkout log](../reports/release-check.md) records the earlier 19-page edition and its digest.

## Editing

Each top-level heading starts a page. The following `@` line names its evidence in repository-relative paths. Each footer gives the first file and a 16-digit SHA-256 prefix. The inventory lists the complete hashes. Table widths are in points. Bracketed citations link to the final page, where each entry links to its source.

After reviewing deliberate changes, regenerate only the paper inventory and inspect its diff before rebuilding. Preserve the original archive inventories.

```sh
PYTHONPATH=paper python3 -c 'import build; print(build.inventory()[2], end="")' > paper/sources.sha256
git diff -- paper/sources.sha256
make -C paper
make -C paper check
```
