# feedfold

Fold a busy feed into **one Atom entry per day**.

## Usage

```bash
python3 -m feedfold     # accumulate, then serve http://127.0.0.1:8787/<site>
```
currently site only support `v2ex`.

It reads `.feedfold.toml` from the working directory, or `--config PATH`.
[.feedfold.example.toml](./.feedfold.example.toml) is a commented copy of every key.

## Development

```bash
git config core.hooksPath .githooks   # enable the pre-commit hook
uv tool install ruff                  # the hook skips ruff if it is not on PATH
```
