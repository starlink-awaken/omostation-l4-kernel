# L4 Kernel 引导与使用手册

> L4 自我层管理面：域统一注册与 KEMS。

## 这是什么

L4 Kernel 是体系的**自我层**：管理域（domain）的统一注册、生命周期与知识引擎服务（KEMS），
让"系统管理自己"这件事有唯一入口。

## 安装

```bash
uv sync
```

## 快速开始

```bash
uv run l4-kernel --help
```

## 命令参考

| 入口 | 用途 |
|---|---|
| `l4-kernel` | 自我层管理 CLI |

## 示例

- [`../examples/l4_kernel_demo.sh`](../examples/l4_kernel_demo.sh)

## 延伸阅读

- [README.md](../README.md) · [docs/ARCHITECTURE.md](ARCHITECTURE.md)
