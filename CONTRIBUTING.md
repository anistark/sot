# SOT Contributing Guidelines

The SOT community appreciates your contributions via [issues](https://github.com/anistark/sot/issues) and [pull requests](https://github.com/anistark/sot/pulls).

When submitting pull requests, please follow the style guidelines of the project, ensure that your code is tested and documented, and write good commit messages, e.g., following [these guidelines](https://chris.beams.io/posts/git-commit/).

By submitting a pull request, you are licensing your code under the project [license](LICENSE) and affirming that you either own copyright (automatic for most individuals) or are authorized to distribute under the project license (e.g., in case your employer retains copyright on your work).

## Setup

### Prerequisites

- [uv](https://github.com/astral-sh/uv) - Fast Python package manager (recommended)
- [just](https://github.com/casey/just) - Command runner (recommended)

### Method 1: Using uv (Recommended)

```sh
# Sync dependencies including dev dependencies
uv sync --dev

# Install in development mode
uv pip install -e .

# Or use the justfile command
just setup-dev
```

### Method 2: Traditional pip setup

```sh
python3 -m venv .venv
source .venv/bin/activate

# Install Dependencies
pip install -e .

# Set Up Development Environment
just setup-dev
```

This will install additional development dependencies like `watchdog` and `textual-dev` for hot reloading and advanced debugging.

## 🔧 Development Workflow

### Installation Commands

Before running SOT, you may want to install it. Here are the available installation commands:

#### Build SOT Locally
```sh
just build
```
Builds SOT in the current virtual environment. Useful for testing the package locally without system-wide installation.

#### Install SOT System-wide
```sh
just install
```
Installs SOT system-wide using `uv pip install --system --break-system-packages .`. This makes the `sot` command available globally from any terminal.

#### Uninstall SOT
```sh
just uninstall
```
Uninstalls SOT from both system-wide and local installations, then cleans up all development files. Use this to completely remove SOT from your system.

### Running SOT

To install and run SOT directly:

```sh
just sot
```

This command will:
1. Install SOT in editable mode using `uv pip install .`
2. Run the SOT application with any provided arguments

Examples:
```sh
# Run SOT normally
just sot

# Show SOT help
just sot --help

# Run disk benchmarking
just sot bench

# Show benchmark help
just sot bench --help
```

### Hot Reload Development (Recommended)

For the best development experience with automatic restarts on file changes:

```sh
just dev-watch
```

### Alternative Development Modes

```sh
# Basic development mode
just dev

# Development with debug logging to file
just dev-debug

# Development with Textual console for advanced debugging
just dev-console
```

### Useful UV Commands

If you're using uv for package management, here are some helpful commands:

```sh
# Sync dependencies
uv sync

# Sync dev dependencies
uv sync --dev

# Add a new package
uv add package-name

# Add a dev dependency
uv add --dev package-name

# Remove a package
uv remove package-name

# Show dependency tree
uv tree

# Generate lock file
uv lock
```

### Development Tools

#### VS Code Integration

If using VS Code, the project includes debug configurations in `.vscode/launch.json`:

- **SOT Development** - Basic development mode with debugging
- **SOT with Network Interface** - Test with specific network interface
- **SOT Production Mode** - Test the production build

#### Textual Console

For advanced debugging, run the Textual console in a separate terminal:

```sh
# Terminal 1
textual console

# Terminal 2
just dev-console
```

This provides real-time insights into widget rendering, events, and performance.

#### Screenshots and Debugging

While in development mode, you can:
- Press `s` to save a screenshot
- Press `d` to toggle dark/light mode
- Press `q` or `Ctrl+C` to quit
- Check `sot_debug.log` for detailed logs

## 🧪 Code Quality

### Linting and Formatting

Before submitting changes, ensure your code passes quality checks:

#### Using Just (Recommended)
```sh
# Check code style and formatting
just lint

# Run type checking
just type

# Auto-fix type issues
just type-fix

# Auto-format code
just format
```

#### Manual Commands

**With uv:**
```sh
# Format code
uv run isort .
uv run black .
uv run blacken-docs README.md

# Run linting
uv run black --check .
uv run flake8 .

# Run type checking
uv run mypy src/sot

# Install missing type stubs
uv run mypy --install-types --non-interactive src/sot
```

**With pip:**
```sh
# Format code
isort .
black .
blacken-docs README.md

# Run linting
black --check .
flake8 .

# Run type checking
mypy src/sot

# Install missing type stubs
mypy --install-types --non-interactive src/sot
```

The project uses:
- **Black** for code formatting
- **isort** for import sorting
- **flake8** for linting
- **mypy** for type checking
- **blacken-docs** for documentation formatting

### Testing

```sh
just test                                   # the whole suite
uv run pytest tests/test_tui.py -k drawer   # one area
```

- `tests/test_tui.py`, `tests/test_views.py` drive the app headless with Textual's pilot (`app.run_test()`): keys, view switches, theme switches, dialogs
- `tests/test_snapshots.py` compares every view, in both themes, against SVG snapshots in `tests/__snapshots__/`. `tests/fake_system.py` pins every data source (psutil, platform, clock, process list, volumes) so snapshots match on any machine
- After an intended visual change, update the snapshots and review the diff before committing:

```sh
uv run pytest tests/test_snapshots.py --snapshot-update
```

A failing snapshot run writes `snapshot_report.html` with a side-by-side diff.

For a manual look:

```sh
just dev                                    # run from source
python src/dev/dev_runner.py --debug --log test.log
```

## 📦 Adding Dependencies

### Using uv (Recommended)

For runtime dependencies:
```sh
uv add package-name
# Or using just
just uv-add package-name
```

For development dependencies:
```sh
uv add --dev package-name
# Or using just
just uv-add-dev package-name
```

This will automatically update `pyproject.toml` and `uv.lock`.

### Manual Method

1. **Runtime dependencies**: Add them to `pyproject.toml` under `dependencies`
2. **Development dependencies**: Add them to `pyproject.toml` under `[tool.uv] dev-dependencies`
3. Run `uv sync --dev` to install the new dependencies
4. Test that the dependency works correctly

### Dependency Guidelines

- Pin major versions for runtime dependencies (e.g., `requests>=2.25.0`)
- Be more specific with development tool versions for consistency
- Always test new dependencies across supported Python versions

## 📦 DEB and RPM Packages

`.github/workflows/release-binaries.yml` builds the packages on an x86-64 and an ARM runner, installs each one on Debian, Ubuntu, Fedora and Rocky Linux, and only then uploads them to the release. It also runs, without the upload, on pull requests that touch the packaging.

- `scripts/build_packages.sh` builds both packages for the machine it runs on. They bundle their own Python in `/opt/sot/python`
- `scripts/test_package.sh` installs a package, runs sot and removes it again. Run it in a container:

```sh
docker run --rm -v "$PWD:/sot:ro" debian:12-slim /sot/scripts/test_package.sh /sot/dist/sot-v7.0.0-arm64.deb
```

## 📖 Man Page

SOT includes a man page that is automatically generated from the argparse configuration using `argparse-manpage`.

### Building the Man Page

The man page is built automatically as part of the build and publish process:

```sh
# Build just the man page
just build-man

# Or directly
uv run python scripts/build_manpage.py
```

The generated man page will be at `man/sot.1`.

### Testing the Man Page Locally

```sh
# Build and view the man page
just build-man
man ./man/sot.1
```

### Man Page Updates

The man page is generated from:
- `build_parser()` in `src/sot/_app.py`, the same parser the CLI uses
- The extra sections (examples, keys, configuration) in `scripts/build_manpage.py`

Regenerate it after changing CLI arguments, subcommands or keys (`just build-man`; publishing does it too).

The man page is packaged in:
- **Source distribution (sdist)**: `man/sot.1`
- **Wheel**: `share/man/man1/sot.1` (auto-installed)
- **Homebrew**: Installed to `/usr/local/share/man/man1/sot.1` or `/opt/homebrew/share/man/man1/sot.1`

See `HOMEBREW_MANPAGE.md` for Homebrew-specific installation details.

## 📚 Docs Site

The docs at [anistark.github.io/sot](https://anistark.github.io/sot/) are built with [Eleventy](https://www.11ty.dev/), Tailwind CSS and TypeScript from `docs/`, and published to GitHub Pages by `.github/workflows/docs.yml` on every push to `main`. You need Node.js 22.18 or newer (`docs/.nvmrc` pins the version CI uses).

```sh
just docs-dev      # serve with live reload at http://localhost:8080/sot/ and on your LAN / Tailscale
just docs-build    # build into docs/_site, as CI does
```

Pages are Markdown in `docs/src/`. The `--help` output, the key bindings table and the config template are not written by hand: `scripts/build_docs_data.py` reads them from sot (`build_parser()`, the keymap and `EXAMPLE`) into `docs/src/_data/sot.json`, so changing a flag or a binding updates the docs too. Each page is also published as Markdown, listed in `/llms.txt`, for agents. See `docs/README.md` for how the site fits together.

## 🏗️ Project Structure

```sh
src/sot/
├── _app.py              # CLI: build_parser(), run(), routes subcommands to views
├── _config.py           # config.toml and the remembered theme
├── _theme.py            # SotTheme: colors, design, Textual theme, ThemedStream
├── _collectors.py       # shared data: ProcessSampler, listening ports, dev environments
├── _metrics.py          # sot --json; bump SCHEMA_VERSION when a field changes or goes
├── styles/sot.tcss      # frames and theme-scoped CSS
├── tui/
│   ├── app.py           # SotApp: one mode per view, drill-down, picker, keymap
│   ├── base.py          # SotBaseApp: themes, confirmations, process actions
│   ├── screen.py        # SotScreen: header, footer, drawer, filter, rebuild on theme change
│   ├── state.py         # SotWidget: kept state across rebuilds, pausable polling
│   ├── keymap.py        # every default binding, each with an id
│   ├── refresh.py       # refresh intervals
│   ├── commands.py      # command palette provider
│   ├── details.py       # what the detail drawer shows
│   ├── components/      # header, tables, drawer, filter bar, picker
│   └── views/           # overview, processes, disks, system, bench, clean
├── widgets/             # overview panels (cpu, memory, disk, network, ...)
├── bench/ clean/ disk/ info/   # the logic behind each command and its printed output
src/dev/                 # development runner and tools (not packaged)
tests/                   # pytest, pilot tests, snapshots
```

### Adding a view

1. Subclass `SotScreen` in `src/sot/tui/views/` with a `MODE` and `compose_view()`
2. Add it to `VIEWS` in `tui/keymap.py` (header tab and number key) and `SotApp.MODES`
3. Build lists on `SotTable`, panels on `BaseWidget`, and poll with `every()` so the view pauses while hidden
4. Name every new binding with an id (`sot.<view>.<action>`) so it can be remapped
5. Add snapshots for both themes in `tests/test_snapshots.py`

### Themes and colors

Colors and component styles come from the active `SotTheme` in `_theme.py`; never hardcode a color (`tests/test_theme.py` fails if one appears). To add a theme, define a `SotTheme` with its `Colors`, `Design` and Textual theme, and add it to `THEMES`.

### Common Issues

1. **Widget not updating:** Check if `self.refresh()` is called after data changes
2. **Layout problems:** Verify CSS grid settings and widget dimensions  
3. **Performance issues:** Use `set_interval()` with appropriate delays
4. **Import errors:** Ensure `PYTHONPATH` includes `src/`

### Logging

Add debug logging to your widgets:

```py
from textual import log

class MyWidget(Widget):
    def update_data(self):
        log("Updating widget data")
        # ... your code
```

## 📚 Resources

- [Textual Documentation](https://textual.textualize.io/)
- [Rich Documentation](https://rich.readthedocs.io/)
- [psutil Documentation](https://psutil.readthedocs.io/)
- [SOT Architecture Overview](README.md#features)

## 🤝 Getting Help

- 🐛 **Bug Reports:** [GitHub Issues](https://github.com/anistark/sot/issues)
- 💡 **Feature Requests:** [GitHub Discussions](https://github.com/anistark/sot/discussions)
- 💬 **Questions:** Feel free to open an issue with the `question` label

---

Happy coding! 🎉 Your contributions help make SOT better for everyone.
