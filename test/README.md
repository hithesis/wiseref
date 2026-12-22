<div align="right">
  <b>English</b> | <a href="./README.zh-CN.md">简体中文</a>
</div>

# Test suite

Run all commands from the repository root. Python suites require Python 3.10+ and the packages in [requirements-ci.txt](requirements-ci.txt):

```sh
python3 -m pip install -r test/requirements-ci.txt
```

## Standard checks

```sh
make check          # core, boundaries, flags, history, lifecycle, langs, builtins, ctex, cjk-spacing
make check-doc      # .sty sync, manual metadata, and live output/link verification
make ctan           # build and verify the CTAN upload archive
make check-examples # compile shipped examples from the unpacked CTAN archive
python3 test/test-ci.py
```

## Extended matrices

```sh
python3 test/packages.py --suite portable --work /tmp/wiseref-portable
python3 test/packages.py --work /tmp/wiseref-packages
python3 test/ctan.py --download --cache /tmp/wiseref-ctan-cache --work /tmp/wiseref-ctan
```

Pass `--help` to any script in `test/` for filtering flags (`--suite`, `--cases`, `--engines`, `--classes`, `--languages`).
