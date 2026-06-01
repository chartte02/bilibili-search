# Bilibili API 参考

## 搜索 API

```
GET https://api.bilibili.com/x/web-interface/wbi/search/type
```

参数：
- `search_type` = `video`
- `keyword`: 搜索关键词
- `page`: 页码 (1-50)
- `order`: totalrank | click | pubdate | dm | stow
- `duration`: 0=全部, 1=<10min, 2=10-30min, 3=30-60min, 4=>60min
- `tids`: 分区 ID, 0=全部
- `w_rid`: WBI MD5 签名
- `wts`: Unix 时间戳

## 视频信息 API

```
GET https://api.bilibili.com/x/web-interface/view?bvid={BV号}
```

不需要 WBI 签名。返回 `data.cid`, `data.aid`, `data.stat` 等。

## 播放器/字幕 API

```
GET https://api.bilibili.com/x/player/wbi/v2?aid={aid}&cid={cid}
```

需要 WBI 签名。`data.subtitle.subtitles` 数组包含字幕轨道信息。

## 评论 API

```
GET https://api.bilibili.com/x/v2/reply/main
```

参数：
- `type`: 1=视频
- `oid`: 视频 avid
- `mode`: 0=时间, 1=热度
- `next`: 页码
- `ps`: 每页条数 (1-20)

## 导航/WBI 密钥 API

```
GET https://api.bilibili.com/x/web-interface/nav
```

从 `data.wbi_img.img_url` 和 `sub_url` 提取 `img_key` 和 `sub_key`。

## 参考

- [bilibili-API-collect](https://github.com/SocialSisterYi/bilibili-API-collect)
- [WBI 签名文档](https://github.com/SocialSisterYi/bilibili-API-collect/blob/master/docs/misc/sign/wbi.md)
