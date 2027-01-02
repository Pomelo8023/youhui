# 可选：将证书放到本目录（fullchain.pem / privkey.pem），再在 conf.d 中启用 443 server。
# 目录存在即可满足 docker-compose 的只读挂载，未放证书时默认只提供 HTTP 80。