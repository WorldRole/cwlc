# 双色球 H5 自建部署（脱离豆包发布平台）

同一份单文件 H5，自己抓数据、自己托管。好处：

- 刷新频率从「每小时」提到 **10 分钟级**（GitHub Actions）或 **任意频率**（自己的服务器 cron）
- 页面不再叠加「豆包AI生成」标识
- 页面代码和数据链路跟当前线上版完全一致，只是把「发布」换成自己的托管

## 目录

```
selfhost/
├─ site/index.html          # 页面模板（含 ANALYSIS_DATA 注入标记区、内嵌应用 base64）
├─ scripts/
│  ├─ fetch_ssq.sh          # 官网开奖 → Supabase 表 ssq_draws（需 service_role key）
│  ├─ crawl_analysis.py     # 乐彩网/彩经网/牛彩网/中彩网 分析文章 + 多期归档
│  ├─ crawl_news.py         # 今日头条资讯
│  └─ inject_analysis.py    # 把数据注入页面（含内嵌应用同步刷新），输出 dist/index.html
├─ refresh_local.sh         # 一键跑完整流程（本机 / 服务器）
└─ .github/workflows/refresh.yml  # GitHub Actions：每 10 分钟跑一次并发布 Pages
```

## 方案 A：GitHub Pages（免费，每 10 分钟）

1. 新建一个仓库（建议 Private，页面仍可公开访问），把 `selfhost/` 里的内容推到仓库根目录：
   ```bash
   cd selfhost
   git init && git add -A && git commit -m "init"
   git remote add origin git@github.com:<你的账号>/ssq-live.git
   git push -u origin main
   ```
2. 仓库 Settings → Secrets and variables → Actions → New repository secret
   - 名称：`SSQ_WRITE_KEY`
   - 值：`ssq_service_key.txt` 里那一行 service_role key
3. Settings → Pages → Build and deployment → Source 选 **GitHub Actions**
4. Actions 里手动跑一次 `refresh-ssq`（Run workflow），确认绿色通过
5. 访问 `https://<你的账号>.github.io/ssq-live/`

说明：
- GitHub 的 cron 最小 5 分钟，`*/10` 可用，但高峰期常延迟 5–15 分钟，不是严格 10 分钟。
- 归档文件 `analysis_archive.json` 由 workflow 自动提交回仓库，所以多期留存不会丢。
- 仓库 60 天无提交会自动暂停 schedule，页面仍可用，重新手动跑一次即可恢复；想彻底稳定就用方案 B。

## 方案 B：自己的服务器 / VPS（最稳，可到 5 分钟）

```bash
# 服务器上：python3、jq、curl 都要有
sudo apt install -y python3 jq curl
pip3 install beautifulsoup4

cd /path/to/ssq-live
echo '<service_role key>' > ssq_service_key.txt
bash refresh_local.sh          # 手动跑一次，产出 dist/index.html

# 每 5 分钟刷新
crontab -e
*/5 * * * * cd /path/to/ssq-live && bash refresh_local.sh >> refresh.log 2>&1
```

Nginx 托管 `dist/`：

```nginx
server {
    listen 80;
    server_name ssq.example.com;
    root /path/to/ssq-live/dist;
    index index.html;
    location / { try_files $uri $uri/ /index.html; }
}
```

## 数据与密钥

- Supabase：`https://bdzjoecuaqwlmkdrmgfh.supabase.co`，表 `ssq_draws`
- 写入必须用 service_role key（匿名写权限已收回，实测 anon 会 401）
- 页面里只嵌入 `publishable` 公钥，读数据是公开的，前端不涉及密钥

## 常见问题

- **抓取失败**：乐彩网有 429 限流，脚本已做多来源冗余 + 限速重试；单站失败不影响其它站，页面用上一次归档数据。
- **只看到当前期**：归档从第一次运行开始累积，最多保留 12 期，展示最近 3 期。
- **想改页面样式**：改 `site/index.html` 即可，别删 `/* === ANALYSIS_DATA_START === */` 标记区，注入脚本靠它定位。
