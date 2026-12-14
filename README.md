# garsyn

一键启动的 `MiniMax-H3-uncensored` 视频工具：提示词、附件、下载。

## 一键启动

### Windows

双击 `启动.bat`

### macOS

双击 `启动.command`  
（若被拦截：右键 → 打开）

### Linux

```bash
chmod +x start.sh
./start.sh
```

或直接：

```bash
python -m pip install -r requirements.txt
python -m garsyn
```

首次打开后，在窗口里保存一次 XiuAI API Key。之后会写到 `~/.garsyn/config.env`，下次一键启动自动读取。

成片保存在 `~/.garsyn/jobs/<id>/output.mp4`，也可在界面下载。

## 打包成独立可执行文件

```bash
python -m pip install -r requirements.txt
python build_app.py
```

产物在 `dist/garsyn`（Windows 为 `dist/garsyn.exe`）。把该文件拷到本机后双击即可，不需要再开终端起服务。

## 命令行（可选）

```bash
export XIUAI_API_KEY=your-key
python -m garsyn video \
  -p "5 second clip" \
  -i ./ref1.jpg \
  -i ./ref2.jpg \
  -o ./out.mp4
```

## 注意

- 这是视频任务模型，不是聊天模型。
- 返回的视频链接会过期，应用会立刻下载到本地。
- 密钥只保存在本机 `~/.garsyn/config.env`，不要提交到仓库。
