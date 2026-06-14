# 东方财富股吧爬虫（改进版）

> 基于 [zcyeee/EastMoney_Crawler](https://github.com/zcyeee/EastMoney_Crawler) (MIT License) 进行改进、适配与重新发布。

## 改进动机

原项目未对东方财富的反爬机制做针对性处理。在高频爬取时，东方财富会静默返回风控页面（验证码、访问频繁提示、或跳转到其他股吧），但原项目未检测这些信号，直接将风控页面的 HTML 当作正常数据解析入库，导致**大量错误数据混入**。

本改进版重点关注**风控检测与自动恢复**，确保入库数据可靠。代价是**爬取速度显著降低** —— 这是故意为之。

## 主要改进

### 1. 风控检测与自动恢复
- 实时检测页面内容是否包含风控关键词（验证码、访问过于频繁、目标股票名称消失）
- 触发风控后立即关闭浏览器，等待 120 秒后自动重启
- 支持自定义风控检测文本（`--risk-text`），适配不同股票
- URL 校验：检测页面跳转后 URL 中是否仍包含目标股票代码

### 2. 主动重启策略
- 每 **50 次请求**自动关闭并重启浏览器，避免积累触发验证码
- 爬取约 **700 页后**通常需要更换 IP 才能继续

### 3. 数据可靠性
- 风控页面不再被当作正常数据入库
- 增量缓冲写入，减少 IO 同时保证数据不丢失
- 评论爬取增加主贴正文、摘要、点赞数、发帖时间等字段

### 4. 存储层替换
- 从 MongoDB 替换为 **Excel (.xlsx)** 存储，使用 pandas + openpyxl
- 零依赖部署，无需安装数据库
- 保持 MongoDB 兼容的查询 API（`find`/`find_one`/`insert_many`）

### 5. 服务器适配
- 支持 `--headless` 无头模式，适合 Linux 服务器后台运行
- CLI 命令行入口（`start.py`），支持参数化调用
- Docker 部署支持

### 6. 其他
- 从 Selenium/Chromedriver 迁移到 **Playwright**，稳定性更好
- 自动补充 URL 协议前缀，修复相对路径导致的链接失效

## 特点

- **速度慢** — 每次请求间隔 1-4 秒随机延迟，每 50 次请求主动重启浏览器并等待 30-120 秒
- **700 页限制** — 约 660-700 页后会触发 IP 层面风控，需更换 IP 继续
- **适合挂机** — 设计目标就是放在服务器上慢慢跑，稳定比速度重要

## 文件结构

| 文件 | 说明 |
|------|------|
| `crawler_update.py` | **改进版爬虫核心**，含风控检测与自动恢复 |
| `crawler.py` | 旧版爬虫（Playwright 迁移版） |
| `start.py` | CLI 命令行入口，支持参数化运行 |
| `main.py` | Python 脚本入口，直接调用函数 |
| `parser.py` | HTML 解析器（帖子 / 评论） |
| `excel_handler.py` | Excel 数据存储层 |
| `mongodb.py` | MongoDB 存储层（保留，未使用） |
| `stealth.min.js` | 反自动化检测脚本（MIT License） |

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. 命令行运行

```bash
# 爬取帖子
python start.py --mode post --stock 000001 --start-page 1 --end-page 100 --headless

# 爬取评论（需先爬取帖子）
python start.py --mode comment_date --stock 000001 --start-date 2024-01-01 --end-date 2024-12-31 --headless

# 断点续爬（按 post_id 范围）
python start.py --mode comment_id --stock 000001 --start-id 1000 --end-id 2000 --headless
```

### 3. 脚本运行

编辑 `main.py`，取消对应行的注释后直接运行：

```bash
python main.py
```

## 命令行参数详解

### 必选参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `--mode` | `str` | 运行模式，三选一：`post`（爬帖子）、`comment_date`（按日期爬评论）、`comment_id`（按 ID 断点续爬） |
| `--stock` | `str` | 股票代码，6 位数字，例如 `000001`、`600833` |

### 可选参数（全局）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--risk-text` | `str` | `示例股票名称` | 风控检测关键词。程序会在每个页面中搜索该文本，若页面中不存在此关键词，判定为被风控跳转，自动重启浏览器并等待 120 秒。应设置为目标股票的简称，如 `平安银行` |
| `--headless` | flag | 关闭 | 启用无头模式。有 GUI 环境无需开启；Linux 服务器或 Docker 环境必须开启 |

### post 模式专属参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `--start-page` | `int` | 起始页码，从 1 开始 |
| `--end-page` | `int` | 结束页码，如超过最大页数则自动截断为最大页数 |

```bash
# 示例：爬取 000001 股吧第 1 到第 500 页的帖子
python start.py --mode post --stock 000001 --start-page 1 --end-page 500 --headless
```

### comment_date 模式专属参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `--start-date` | `str` | 起始日期，格式 `YYYY-MM-DD`，如 `2024-01-01` |
| `--end-date` | `str` | 结束日期，格式 `YYYY-MM-DD`，如 `2024-12-31` |
| `--target-excel` | `str` | （可选）指定帖子数据 Excel 文件名（不含 `.xlsx` 后缀）。不指定则默认使用 `post_股票代码` |

```bash
# 示例：爬取 2024 全年的评论
python start.py --mode comment_date --stock 000001 --start-date 2024-01-01 --end-date 2024-12-31 --headless

# 使用自定义帖子数据源
python start.py --mode comment_date --stock 000001 --start-date 2024-01-01 --end-date 2024-06-30 --target-excel post_000001_backup
```

### comment_id 模式专属参数（断点续爬）

| 参数 | 类型 | 说明 |
|------|------|------|
| `--start-id` | `int` | 起始 post_id（从错误日志中获取） |
| `--end-id` | `int` | 结束 post_id（从错误日志中获取） |

```bash
# 示例：从 post_id 1000 续爬到 2000
python start.py --mode comment_id --stock 000001 --start-id 1000 --end-id 2000 --headless
```

> **断点续爬说明**：评论爬取中断时，程序会打印出错的 post_id 和应爬取的 ID 范围，将这些 ID 作为 `--start-id` / `--end-id` 传入即可从中断处继续。

### 参数搭配规则

| `--mode` | 必配参数 | 可选参数 |
|-----------|----------|----------|
| `post` | `--stock` `--start-page` `--end-page` | `--risk-text` `--headless` |
| `comment_date` | `--stock` `--start-date` `--end-date` | `--target-excel` `--risk-text` `--headless` |
| `comment_id` | `--stock` `--start-id` `--end-id` | `--target-excel` `--risk-text` `--headless` |

## 使用流程

1. **先爬帖子**：`--mode post`，指定页数范围
2. **再爬评论**：`--mode comment_date`，指定日期范围（必须在帖子日期范围内）
3. 数据输出到 `post_target/post_XXXXXX.xlsx` 和 `comments_target/comment_XXXXXX.xlsx`

## 爬取速度参考

| 阶段 | 速度估计 |
|------|----------|
| 帖子爬取 | 约 2-3 页/分钟（含随机延迟和缓冲写入） |
| 评论爬取 | 约 1-2 帖/分钟（含正文提取和评论解析） |
| 700 页后 | **需换 IP**，否则被风控封锁 |

## 注意事项

- 评论爬取依赖帖子数据，确保先完成帖子爬取
- 不要禁用图片加载来提速，这会显著增加被风控的概率
- 风控触发后程序会自动等待并重启，无需人工干预
- 断连后可通过 `--mode comment_id` 按 post_id 断点续爬

## 开源协议

本项目基于原项目 [zcyeee/EastMoney_Crawler](https://github.com/zcyeee/EastMoney_Crawler)（MIT License）进行修改和重新发布，沿用 [MIT License](LICENSE)。

`stealth.min.js` 来自 [puppeteer-extra](https://github.com/berstend/puppeteer-extra)，MIT License。
