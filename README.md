# garsyn

把 `MiniMax-H3-uncensored` 封装成本地可调用工具：提交提示词、附带图片，轮询完成后下载到本地。

## 准备

```bash
python -m pip install -r requirements.txt
export XIUAI_API_KEY=your-key
```

密钥只放环境变量，参见 `.env.example`。不要写进仓库。

## Web 界面

```bash
python -m garsyn.web
```

浏览器打开 `http://127.0.0.1:7860`。页面可填写提示词、上传附件、查看任务，完成后直接下载到本地。成片也会保存在 `~/.garsyn/jobs/<id>/output.mp4`。

可选参数：

```bash
python -m garsyn.web --host 127.0.0.1 --port 7860
```

## 命令行

纯文本：

```bash
python -m garsyn -p "A slow dolly shot of a ceramic cup on a sunlit desk" -o cup.mp4
```

带本地附件：

```bash
python -m garsyn \
  -p "5 second clip, matching the reference images" \
  -i ./ref1.jpg \
  -i ./ref2.jpg \
  -o ./out.mp4 \
  --duration 5 \
  --resolution 768P \
  --ratio 9:16
```

常用参数：

| 参数 | 说明 |
| --- | --- |
| `-p` / `--prompt` | 提示词 |
| `-i` / `--image` | 本地图片，可重复 |
| `-o` / `--output` | 下载路径，默认 `output.mp4` |
| `--duration` | 4–15 秒，默认 5 |
| `--resolution` | 如 `768P`、`2K` |
| `--ratio` | 如 `9:16`、`16:9` |
| `--image-role` | `reference_image`（默认）、`first_frame`、`last_frame` |
| `--no-audio` | 静音成片 |

底层走 XiuAI 原生视频接口：

1. `POST /v2/video_generation`
2. `GET /v2/query/video_generation/{task_id}`
3. 下载返回的临时视频地址到 `-o`

## 代码调用

```python
from garsyn import generate_video

result = generate_video(
    "5 second clip",
    images=["./ref1.jpg", "./ref2.jpg"],
    output="./out.mp4",
    duration=5,
    resolution="768P",
    ratio="9:16",
)
print(result["task_id"], result["output"])
```

## 注意

- 这是视频任务模型，不是聊天模型。Grok Build / Cursor 的 Override OpenAI Base URL 走聊天接口会返回 400。
- 返回的视频链接有签名和过期时间，工具会立刻下载到本地。
- 同一把密钥调用 `POST /v1/messages` 会失败，因为按视频任务计费，不能当文本中转。
