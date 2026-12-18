# 行序车务部署

**环境**　Linux、Docker Compose、OpenSSL、Nginx。使用固定 IPv4 地址和对应的可信 HTTPS 证书，无需域名。

## 1. 首次启动

初始化脚本提示输入域名时，**直接填用户访问的 IP**，不带协议、端口或路径。

```sh
git clone https://github.com/interesting-OSS/company_car.git
cd company_car
sudo sh deploy/init.sh
sudo docker compose up -d --build --wait
sudo docker compose exec web python manage.py  # 创建首位管理员
```

## 2. 配置 HTTPS

1. 在同机 Nginx 的 `http` 块中加载 [反向代理配置](deploy/nginx.conf.example)，将 `fleet.example.com` 换成上面的 IP，修改证书和私钥路径。
2. 执行 `sudo nginx -t && sudo nginx -s reload`。对外只开放应用端口 `443`，上游保持 `127.0.0.1:8876`。
3. 访问 `https://<IP>/healthz`，返回 `{"ok":true}` 后，打开 `https://<IP>/` 登录。

## 3. 后续更新

先备份并保留 `.env` 和 `data/`（数据库、照片）。在项目目录执行以下命令。

```sh
git pull --ff-only
sudo docker compose up -d --build --wait
```
