# Omega technical report

[Omega.pdf](Omega.pdf) is a 19-page engineering report with eight figures. The report uses the evidence available at the figure commit `f58524c`. It predates subsequent optional extensions. It is an author report with agent assistance and has no independent peer review.

## Offline build

Use Python 3.11 or newer with ReportLab 4.4.10 and pypdf. From the repository root run the following commands.

```sh
make -C paper
make -C paper check
```

The [render entry point](render.py) runs the pinned renderer from the repository root with a relative image path. This keeps the PDF image identifier stable across checkout locations. Use the Makefile or this entry point for releases. Running the original renderer directly includes a path-dependent identifier. The comparison builds in a temporary directory and leaves the release PDF untouched.

The first command builds the PDF using [text.md](text.md), the local vector renderer and the [five board plots](../docs/figures/). The second verifies the inputs, embedded hash prefixes, section count and a second byte-identical build with the same runtime. The build aborts on mismatched inputs or overflowing pages. No network, board, GDS or EDA application is required.

The [source inventory](sources.sha256) binds every page to named local files. Pages that cite an archive manifest rely on the checks inside that directory. Use the six manifest commands in the [root guide](../README.md#reproduction) before relying on their contents. Archived timing tools, interfaces and assumptions differ across experiments. See sections 11–12 before interpreting clock margins.

The source format uses a heading per page, an evidence line beginning with `@`, and table widths in points. For an intentional revision, review the relevant artifacts and renew their entries in the paper inventory. Leave historical archive manifests unchanged.
