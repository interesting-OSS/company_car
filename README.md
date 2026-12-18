# 行序车务 · company_car

公司车辆预约管理网页版。员工用工号和密码登录，申请用车、查看派车结果、提交还车照片。管理员维护账号和车辆，处理派车、补派与还车验收。

## 首次部署

使用独立域名、HTTPS 证书和一台安装了 Docker Engine、Compose 插件、OpenSSL 及 Nginx 的 Linux 服务器。将代码放入专用目录，挂载好持久化数据盘。在含有 `compose.yaml` 的目录下执行以下命令。

```sh
sudo sh deploy/init.sh
sudo docker compose config --quiet
sudo docker compose up -d --build --wait
sudo docker compose exec web python manage.py
```

1. 初始化脚本只需输入实际域名，自动生成数据库口令并写入服务器的 `.env`。首次部署请使用空的数据目录。
2. 在服务器终端创建首位管理员，密码需 12 至 128 位，不能为纯数字或首尾带空格。系统没有默认账号、车辆或预约。
3. 按 [部署说明](部署说明.md) 和 [Nginx 示例](deploy/nginx.conf.example) 配置域名、证书与反向代理。确认 `/healthz` 可访问，再用管理员登录，在「账号管理」和「车辆台账」中录入正式数据。

## 代码与数据

| 路径 | 用途 |
| --- | --- |
| `frontend/src/` | uni-app、Vue 3 网页源码 |
| `frontend/dist/build/h5/` | Docker 镜像直接使用的网页构建结果，部署时保留 |
| `server/` | Python 3.12、Flask、SQLAlchemy 后端及管理命令 |
| `deploy/` | 初始化、备份脚本及 Nginx 示例 |
| `compose.yaml`、`Dockerfile` | 应用和 MySQL 8.4 的单机部署配置 |

数据库保存在服务器的 `data/mysql/`，还车照片保存在 `data/files/photos/`。业务数据、员工名单、证书、备份、日志和 `.env` 仅保存在受控环境中，不能提交到代码仓库。正式环境与验收环境请使用不同的数据库、数据目录和凭据。

## 更新

服务器部署已包含的网页无需安装 Node.js。修改前端源码后，在开发机的 `frontend/` 下执行 `npm ci` 和 `npm run build`，检查并一并提交源码和新的 H5 构建结果。新增文件时检查 `.gitignore`、`.dockerignore` 和 Dockerfile 的复制清单。

更新前按[备份与恢复](部署说明.md#备份与恢复)备份。保留原服务器的 `.env` 和 `data/`，更新代码后执行 `sudo docker compose up -d --build --wait`。已有系统无需重新初始化管理员。
