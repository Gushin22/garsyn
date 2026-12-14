# garsyn

`MiniMax-H3-uncensored` 通过 [XiuAI](https://router-api.xiu.ai) 的 OpenAI Responses 接口生成视频。模型 ID 必须原样使用。

```bash
export XIUAI_API_KEY=your-key
python -m garsyn "A slow dolly shot of a ceramic cup on a sunlit desk"
```

请求体与这条调用一致：

```bash
curl https://router-api.xiu.ai/v1/responses \
  -H "Authorization: Bearer $XIUAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"MiniMax-H3-uncensored","input":"Hello"}'
```

成功时状态为 `completed`，成片地址在返回文本的 `<video src="...">` 里。这是同步任务，通常要一分钟左右。地址带签名，过期后需要重新生成，请及时把视频存到自己的存储。

同一把密钥调用 `POST /v1/messages` 会返回 HTTP 400。这个模型按视频任务计费，XiuAI 不会把它当作普通文本中转。

密钥只放在环境变量 `XIUAI_API_KEY`（参见 `.env.example`）。不要把真实密钥写进仓库。

在代码里：

```python
from garsyn import create_response, video_urls

result = create_response("Hello")
print(video_urls(result))
```
