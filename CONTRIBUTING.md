# Contributing to uorbtrade

## Contribute to uorbtrade

Feel like our bot is missing a feature? We welcome your pull requests!

Issues labeled [good first issue](https://github.com/usipipo/uorbtrade/labels/good%20first%20issue) can be good first contributions, and will help you get familiar with the codebase.

## Few pointers for contributions

- Create your PR against the `main` branch.
- Stick to english in both commit messages, PR descriptions and code comments and variable names.
- New features need to contain unit tests, must pass CI (run pytest to get an early feedback) and should be documented with the introduction PR.
- PR's can be declared as draft - signaling Work in Progress for Pull Requests (which are not finished). We'll still aim to provide feedback on draft PR's in a timely manner.

## AI Assisted Contributions

- If you're using AI for your PR, please both mention it in the PR description and do a thorough review of the generated code yourself.
The final responsibility for the code lies with the PR author, not with the AI, which also means that commits must be linked to your (human) account, not some generic AI account.
- **Never let an LLM speak for you** - all comments, issues and PR descriptions should be written in your own words, reflecting your own understanding.
- **Never let an LLM think for you** - only submit contributions you fully understand and can explain.

If you are unsure, discuss the feature in an [issue](https://github.com/usipipo/uorbtrade/issues) before a Pull Request.

## Getting started

Best start by reading the [documentation](https://github.com/usipipo/uorbtrade) to get a feel for what is possible with the bot, or head straight to the source code.

## Before sending the PR

### 1. Run unit tests

All unit tests must pass. If a unit test is broken, change your code to make it pass. It means you have introduced a regression.

#### Test the whole project

```bash
pytest
```

#### Test only one file

```bash
pytest tests/test_<file_name>.py
```

#### Test only one method from one file

```bash
pytest tests/test_<file_name>.py::test_<method_name>
```

### 2. Test if your code corresponds to our style guide

We receive code that fails preliminary CI checks.
To help with that, we encourage contributors to run the linting and type checking tools.

You can manually run checks with `ruff check .` and `mypy orb_bot`.

#### Additional styles applied

- Have docstrings on all public methods
- Use double-quotes for docstrings
- Multiline docstrings should be indented to the level of the first quote
- Doc-strings should follow the reST format (`:param xxx: ...`, `:return: ...`, `:raises KeyError: ...`)

#### Manually run the individual checks

##### Run ruff

Check your code with ruff to ensure that it follows the style guide.

```bash
ruff check .
ruff format .
```

##### Run mypy

Check your code with mypy to ensure that it follows the type-hinting rules.

```bash
mypy orb_bot
```

### 3. Run pre-commit (optional)

```bash
pre-commit run -a
```

## Commit Message Format

We follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <subject>

[optional body]

[optional footer(s)]
```

Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `perf`, `ci`, `revert`

Example:
```
feat(cli): add download-data command with timerange support

The new command supports downloading OHLCV data from multiple exchanges
with configurable timerange, pairs, and output formats.

Closes #123
```

## Code of Conduct

Please note that this project is released with a Contributor Code of Conduct.
By participating in this project you agree to abide by its terms.
See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) if available.

## Security

If you discover a security vulnerability, please report it via email to the maintainer
instead of opening a public issue. This gives us time to fix it before it's exploited.

---

This contributing guide is inspired by [Freqtrade](https://github.com/freqtrade/freqtrade).