# Smolagents document quality study

A small tool that measures synthetic text supplied directly as a Python string.
It returns deterministic compact JSON with a Unicode code-point count, the number
of nonempty lines, and a status of either `ok` or `empty`. The input limit is
4,096 code points. The tool takes no files or URLs and makes no model calls.

```python
from document_quality import DocumentQualityTool

tool = DocumentQualityTool()
print(tool(text="a\n\nb"))
# {"character_count":4,"nonempty_lines":2,"status":"ok"}
```

The study uses Hugging Face's smolagents `Tool` interface from
[release 1.21.2](https://github.com/huggingface/smolagents/releases/tag/v1.21.2).
The [pinned source](https://github.com/huggingface/smolagents/commit/6ab1cce96ef106504434345f741d13c4c2caab14)
carries its own [Apache License 2.0](https://github.com/huggingface/smolagents/blob/6ab1cce96ef106504434345f741d13c4c2caab14/LICENSE).
The contract tests use [pytest](https://github.com/pytest-dev/pytest), under the MIT license.
Hosted publication of this study is authorized by the project owner.

## Verify offline

Use Linux or Ubuntu WSL with Python 3.10, Git and libseccomp. Before running the
check, obtain a clean smolagents checkout from the official HTTPS Git URL at
the exact commit above. Install the packages listed in `requirements.lock`
into a separate directory. For example, in the designated provisioning
environment, run `python3 -m pip install --only-binary=:all: --target "$DEPS" -r requirements.lock`.
Keep the checkout and dependency directory outside this repository.

Set `SMOLAGENTS` and `DEPS` to the absolute paths of those two directories.
From this repository, run

```sh
python3 -I -S offline_check.py preflight --upstream "$SMOLAGENTS" --dependencies "$DEPS"
python3 -I -S offline_check.py test --upstream "$SMOLAGENTS" --dependencies "$DEPS"
python3 -I -S offline_check.py mutation --upstream "$SMOLAGENTS" --dependencies "$DEPS"
```

The check replaces the environment, uses temporary configuration and cache
directories, and loads the process-level network filter before third-party
imports. The mutation check changes the line-counting rule in a disposable
copy and expects the synthetic contract suite to reject it.
