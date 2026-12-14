# MIO 公共榜单部署与验收

当前截图中的 Steam 正常、其余平台失败，说明新版 API 已运行，但上游采集未成功。不能只部署 May 前端，也不能把 RSS 新闻伪装成热榜。

## 采集服务

优先使用自己部署的 NewsNow 或 DailyHotApi。两者均可在独立主机运行。
- https://github.com/newsnext/newsnow
- https://github.com/imsyy/DailyHotApi

NewsNow 参考官方 Docker Compose，默认容器端口 4444；如果运行在 May 同一主机，绑定 127.0.0.1:4444，避免直接暴露。
DailyHotApi 参考其官方部署说明，默认端口以实际配置为准。

在 May 后端实际使用的环境变量文件中设置，例如：
```sh
MAY_MIO_NEWSNOW_URL=http://127.0.0.1:4444
# 可选，部署并实测 DailyHotApi 后再开启：
# MAY_MIO_DAILYHOT_URL=http://127.0.0.1:6688
MAY_MIO_WORKER=1
```

如果采集服务在另一台机器，使用实际可达的地址，不要照搬 localhost。不要把公开演示站当生产 SLA，也不要在没有验证的情况下宣称其可用。

## 部署前逐个验收

在 May 后端所在机器运行（NewsNow 地址按实况替换）：
```sh
for id in baidu weibo zhihu bilibili-ranking douyin; do
  echo "$id"
  curl -fsS --max-time 15 "http://127.0.0.1:4444/api/s?id=$id" | python -c 'import json,sys; x=json.load(sys.stdin); print(x.get("status"),len(x.get("items",[])))'
done
```

有数据才算接通。查看 May 服务日志中 board=... provider=... count=... 或 unavailable attempts=...，区分 HTTP 拒绝、网络、JSON 格式错误和空数据。不要添加假数据。部署最新前后端并重启后端，刷新 MIO，验收百度、微博、知乎、B站、抖音至少四个大众榜单均有真实内容；如果达不到，继续检查采集主机网络或更换合规数据源，保留实际失败状态。

当前没有服务器实测证明上述地址可用。
