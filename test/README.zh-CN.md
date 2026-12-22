<div align="right">
  <a href="./README.md">English</a> | <b>简体中文</b>
</div>

# 测试套件

请在仓库根目录运行以下命令。Python 测试脚本依赖 Python 3.10+ 及 [requirements-ci.txt](requirements-ci.txt) 中的依赖包：

```sh
python3 -m pip install -r test/requirements-ci.txt
```

## 常规检查

```sh
make check          # 核心、边界、短标志、回归、生命周期、多语言、ctex 与中英文间距测试
make check-doc      # 校验 .sty 同步、手册元数据及实时示例输出与超链接
make ctan           # 构建并校验 CTAN 发布归档
make check-examples # 从解包的 CTAN 归档独立编译附带示例
python3 test/test-ci.py
```

## 扩展兼容矩阵

```sh
python3 test/packages.py --suite portable --work /tmp/wiseref-portable
python3 test/packages.py --work /tmp/wiseref-packages
python3 test/ctan.py --download --cache /tmp/wiseref-ctan-cache --work /tmp/wiseref-ctan
```

向 `test/` 下的任意脚本传入 `--help` 可查看筛选参数（如 `--suite`、`--cases`、`--engines`、`--classes`、`--languages`）。
