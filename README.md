# GarbledDeleter

一个用于批量清理 `.txt` 文本中连续 ASCII 内容的小工具。它会读取 `input` 文件夹中的文本，删除达到配置阈值的 ASCII 片段，输出清理后的文本，并生成一份报告记录每段被删除的内容和上下文。

## 目录结构

```text
GarbledDeleter/
  config.json
  garbled_deleter.py
  run.bat
  input/
  output/
```

`input/` 和 `output/` 会在程序运行时自动创建，并已被 `.gitignore` 忽略，避免把用户文本和处理结果提交到 Git。

## 使用方法

1. 把需要处理的 `.txt` 文件放进 `input/` 文件夹。
2. 按需修改 `config.json`。
3. 双击 `run.bat`。
4. 在 `output/` 中查看清理后的同名 `.txt` 文件。
5. 打开 `output/deleted_report.md` 查看所有被删除内容。

也可以在命令行中运行：

```powershell
python garbled_deleter.py
```

可选覆盖配置：

```powershell
python garbled_deleter.py --input-dir .\input --output-dir .\output --min-ascii-run-length 8
```

## 配置文件

默认配置在 `config.json`：

```json
{
  "input_dir": "input",
  "output_dir": "output",
  "min_ascii_run_length": 8,
  "include_ascii_spaces": true
}
```

- `input_dir`：输入目录，默认 `input`。
- `output_dir`：输出目录，默认 `output`。
- `min_ascii_run_length`：连续 ASCII 字符达到多少个就删除，默认 `8`。
- `include_ascii_spaces`：是否把 ASCII 空格和 Tab 算入连续 ASCII，默认 `true`。

## 处理规则

工具只处理 `input/` 第一层的 `.txt` 文件，不递归处理子文件夹。

只要同一行内连续 ASCII 字符数量达到 `min_ascii_run_length`，整段连续 ASCII 内容就会被删除。默认阈值是 8。

换行符永远不会被删除。即使 `include_ascii_spaces` 为 `true`，也只会把空格和 Tab 算进连续 ASCII，不会把 `\r` 或 `\n` 算进去。

例如下面这种随机 ASCII 片段会被按行删除，但保留原来的换行：

```text
( s8 b" j! ' y9 f) G7 l, v( M
4 V" ?0 {, S1 E8 T, D
```

如果文本中存在正常英文、数字、半角标点，并且连续长度达到阈值，也会被删除。这是当前规则的预期行为。

读取编码会按以下顺序自动尝试：

1. `utf-8-sig`
2. `utf-8`
3. `gb18030`

输出文本统一写为 UTF-8。

## 输出报告

`output/deleted_report.md` 会记录：

- 处理过的文件数量
- 失败文件数量
- 删除片段总数
- 当前 ASCII 删除阈值
- 是否把空格和 Tab 算入连续 ASCII
- 每个文件使用的源编码
- 每段删除内容的行号和列号
- 原始字符范围
- 删除段前 4 个字
- 删除段后 4 个字
- 完整删除内容
