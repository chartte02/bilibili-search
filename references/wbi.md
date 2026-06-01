# WBI 签名算法

## 算法流程

1. GET `https://api.bilibili.com/x/web-interface/nav`
2. 从 `data.wbi_img.img_url` 提取 `img_key`（如 `/bfs/wbi/7cd084941338484a.png` → `7cd084941338484a`）
3. 从 `data.wbi_img.sub_url` 提取 `sub_key`
4. `raw = img_key + sub_key`
5. `mixin_key = ""`, 按 `MIXIN_KEY_ENC_TAB[0:32]` 索引从 `raw` 取字符拼接
6. 将 `mixin_key` 缓存 24 小时（每天轮换）

## 请求签名

1. 参数加入 `wts = int(time.time())`
2. 参数按 key 排序
3. URL encode 排序后的参数（过滤特殊字符 `!'()*`）
4. `w_rid = MD5(encoded_params + mixin_key)`
5. 发送含 `w_rid` 和 `wts` 的请求

## MIXIN_KEY_ENC_TAB

```
[46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
 27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
 37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]
```

## 密钥缓存策略

- 基于文件的缓存：`~/.cache/bilibili-search/cache.json`
- TTL: 24 小时（86400 秒）
- 如果 API 返回 -412，自动刷新密钥并重试一次
