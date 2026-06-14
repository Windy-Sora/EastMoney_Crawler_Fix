# crawler_update.py
import os
import random
import re
import time

import pandas as pd
from playwright.sync_api import sync_playwright

from excel_handler import ExcelHandler
from parser import PostParser, CommentParser

check_text = ""

def set_risk_text_checker(text: str, risk_id: str = ""):
    global check_text
    global check_risk_id

    check_risk_id = risk_id
    check_text = text

    print(f"已设置风控文本检查器: '{check_text}'")
    print(f"已设置风控ID检查器: '{check_risk_id}'" if check_risk_id else "未设置风控ID检查器")

def _check_risk_id_flag(url: str) -> int:
    """
    返回:
        0 = 正常
        1 = 不包含 risk_id（风险）
    """
    if not check_risk_id:
        return 0
    if not url:
        return 1
    return 0 if check_risk_id in url else 1

def risk_check(page):
    try:
        html = page.content()
        if check_text not in html:
            return True
        if "访问过于频繁" in html:
            return True
        if "验证码" in html:
            return True
    except Exception:
        return False
    return False

def _safe_get(d: dict, key: str, default=""):
    try:
        v = d.get(key, default)
        return default if v is None else v
    except Exception:
        return default

def _short(text, n=80):
    if text is None:
        return ""
    s = str(text).replace("\n", " ").replace("\r", " ").strip()
    return s if len(s) <= n else s[:n] + "..."

def _flush_buffer(db, buffer_list, label="", flush_every=10):
    if not buffer_list:
        return 0
    if flush_every <= 1 or len(buffer_list) >= flush_every:
        try:
            db.insert_many(buffer_list)
            written = len(buffer_list)
            buffer_list.clear()
            if label:
                a=1
                # print(f"{label} 增量写入完成: 写入={written}，保存地址={db.file_path}")
            return written
        except Exception as e:
            if label:
                print(f"{label} 增量写入失败: err={e} buffer={len(buffer_list)}")
            return 0
    return 0

def _get_newstext_from_page(page) -> str:
    try:
        el = page.query_selector("div.newstext")
        if not el:
            return ""
        txt = el.inner_text()
        if txt is None:
            return ""
        return str(txt).strip()
    except Exception:
        return ""

def _get_abstract_from_page(page) -> str:
    try:
        el = page.query_selector('div[data-type="abstract"][data-abstract]')
        if not el:
            return ""
        val = el.get_attribute("data-abstract")
        if not val:
            return ""
        return str(val).strip()
    except Exception:
        return ""



class PostCrawler(object):
    def __init__(self, stock_symbol: str, headless: bool = False):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.symbol = stock_symbol
        self.start = time.time()
        self.headless = headless   # 新增参数

    def create_webdriver(self):
        if not self.playwright:
            self.playwright = sync_playwright().start()

        if self.browser:
            try:
                self.browser.close()
            except:
                pass

        self.browser = self.playwright.chromium.launch(
            headless=self.headless,          # 使用传入的 headless
            args=["--lang=zh_CN.UTF-8"]
        )

        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/111.0.0.0 Safari/537.36"
        )

        current_dir = os.path.dirname(os.path.abspath(__file__))
        js_file_path = os.path.join(current_dir, "stealth.min.js")

        self.context.add_init_script(path=js_file_path)
        self.page = self.context.new_page()

    def close_webdriver(self):
        if self.page:
            try:
                self.page.close()
            except:
                pass
        if self.context:
            try:
                self.context.close()
            except:
                pass
        if self.browser:
            try:
                self.browser.close()
            except:
                pass
        if self.playwright:
            try:
                self.playwright.stop()
            except:
                pass
            self.playwright = None

    def get_page_num(self):
        url = f"http://guba.eastmoney.com/list,{self.symbol},f_1.html"
        self.page.goto(url)

        _ = self.page.content()
        if risk_check(self.page):
            print(f"[POST] 🚨 风控触发(分页首页): url={url}，立刻重启浏览器并等待120s")
            try:
                self.browser.close()
            except Exception:
                pass
            time.sleep(120)
            self.create_webdriver()
            return self.get_page_num()

        print(f"[POST] 打开分页首页: {url}")
        page_element = self.page.query_selector("ul.paging > li:nth-child(7) > a > span")
        max_page = int(page_element.inner_text())
        print(f"[POST] 最大页数获取成功: {max_page}")
        return max_page

    def crawl_post_info(self, page1: int, page2: int, flush_every: int = 20):
        self.create_webdriver()

        max_page = self.get_page_num()
        current_page = page1
        stop_page = min(page2, max_page)

        parser = PostParser()
        postdb = ExcelHandler(f"post_{self.symbol}", folder="post_target")

        request_count = 0
        buffer_list = []

        while current_page <= stop_page:
            time.sleep(random.uniform(1, 2))
            url = f"http://guba.eastmoney.com/list,{self.symbol},f_{current_page}.html"

            try:
                self.page.goto(url)
                request_count += 1

                _ = self.page.content()
                if risk_check(self.page):
                    print(f"[POST] 🚨 风控触发: page={current_page} url={url}，立刻关闭浏览器并等待120s重启")
                    _flush_buffer(postdb, buffer_list, label="[POST]", flush_every=1)
                    try:
                        self.browser.close()
                    except Exception:
                        pass
                    time.sleep(120)
                    self.create_webdriver()
                    request_count = 0
                    continue

                print(f"[POST] 已获取页面: page={current_page}/{stop_page} req={request_count} url={url}")

                if request_count >= 50:
                    print("[POST] 🔄 达到50次，主动重启浏览器（避免验证码）")
                    _flush_buffer(postdb, buffer_list, label="[POST]", flush_every=1)
                    self.browser.close()
                    time.sleep(30)
                    self.create_webdriver()
                    request_count = 0
                    continue

                list_item = self.page.query_selector_all(".listitem")
                if current_page == 1:
                    list_item = list_item[1:]

                parsed_count = 0
                for idx, li in enumerate(list_item, start=1):
                    dic = parser.parse_post_info(li, context=self.context)
                    post_url = _safe_get(dic, "post_url", "")

                    # ✅ 统一处理各种URL格式（关键修复）
                    if post_url.startswith("//"):
                        post_url = "https:" + post_url
                    elif post_url.startswith("/"):
                        post_url = "http://guba.eastmoney.com" + post_url
                    elif not post_url.startswith("http"):
                        post_url = "http://guba.eastmoney.com/" + post_url

                    dic["post_url"] = post_url


                    buffer_list.append(dic)
                    parsed_count += 1

                    title = _short(_safe_get(dic, "post_title", _safe_get(dic, "title", "")), 80)
                    post_date = _safe_get(dic, "post_date", "")
                    author = _safe_get(dic, "post_author", _safe_get(dic, "author", ""))
                    comment_num = _safe_get(dic, "comment_num", "")

                    # print(
                    #     f"[POST] 解析到帖子#{parsed_count} (列表序号{idx}) "
                    #     f"url={post_url} date={post_date} author={_short(author, 30)} "
                    #     f"comments={comment_num} title={title}"
                    # )

                    _flush_buffer(postdb, buffer_list, label="[POST]", flush_every=flush_every)

                remaining = _flush_buffer(postdb, buffer_list, label="[POST]", flush_every=20)
                print(f"[POST] 入库完成: page={current_page} 写入={parsed_count} 剩余补写={remaining} url={url}")

                current_page += 1

            except Exception as e:
                print(f"[POST] 错误: page={current_page} url={url} err={e}")
                _flush_buffer(postdb, buffer_list, label="[POST]", flush_every=1)
                try:
                    self.browser.close()
                except Exception:
                    pass
                self.create_webdriver()
                request_count = 0

        _flush_buffer(postdb, buffer_list, label="[POST]", flush_every=1)
        self.close_webdriver()

class CommentCrawler(object):
    def __init__(self, stock_symbol: str, headless: bool = False, post_excel_name: str = None):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.symbol = stock_symbol
        self.post_df = None
        self.current_num = 0
        self.headless = headless
        self.post_excel_name = post_excel_name or f"post_{stock_symbol}"

    def create_webdriver(self):
        if not self.playwright:
            self.playwright = sync_playwright().start()

        if self.browser:
            try:
                self.browser.close()
            except:
                pass

        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            args=["--lang=zh_CN.UTF-8"]
        )

        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        )

        current_dir = os.path.dirname(os.path.abspath(__file__))
        js_file_path = os.path.join(current_dir, "stealth.min.js")

        self.context.add_init_script(path=js_file_path)
        self.page = self.context.new_page()

    def close_webdriver(self):
        if self.page:
            try:
                self.page.close()
            except:
                pass
        if self.context:
            try:
                self.context.close()
            except:
                pass
        if self.browser:
            try:
                self.browser.close()
            except:
                pass
        if self.playwright:
            try:
                self.playwright.stop()
            except:
                pass
            self.playwright = None

    def find_by_id(self, start_id: int, end_id: int):
        postdb = ExcelHandler(self.post_excel_name, folder="post_target")

        id_query = {"_id": {"$gte": start_id, "$lte": end_id}, "comment_num": {"$ne": 0}}
        post_info = postdb.find(id_query, {"_id": 1, "post_url": 1})
        self.post_df = pd.DataFrame(post_info)

        n = 0 if self.post_df is None else len(self.post_df)
        print(f"[CMT] 已加载帖子URL列表（按ID筛选）: {n} 条")

    def find_by_date(self, start_date, end_date):
        postdb = ExcelHandler(self.post_excel_name, folder="post_target")

        time_query = {"post_date": {"$gte": start_date, "$lte": end_date}}
        post_info = postdb.find(time_query, {"_id": 1, "post_url": 1})
        self.post_df = pd.DataFrame(post_info)

        n = 0 if self.post_df is None else len(self.post_df)
        print(f"[CMT] 已加载帖子URL列表（按日期筛选）: {n} 条")

    def crawl_comment_info(self, flush_every: int = 1):
        """
        爬取评论信息，输出行类型:
          - newstext: 仅主贴正文（即使无abstract/无评论也会写一行）
          - abstract: 主贴摘要（如存在）
          - comment: 一级评论
          - reply_l2: 二级回复

        同时提取并写入:
          - post_like_count: 主贴点赞数
          - post_time: 主贴时间（每次从页面提取并覆盖更新，不再使用旧时间）
        """
        import re

        def get_post_like_count(page) -> str:
            selectors = [
                "li.likebox span.likemodule",
                "li.likebox .likemodule",
                "span.likemodule",
                "div.likemodule",
            ]
            for sel in selectors:
                try:
                    node = page.query_selector(sel)
                    if not node:
                        continue
                    txt = node.inner_text()
                    if txt is None:
                        continue
                    txt = str(txt).strip()
                    if not txt:
                        continue
                    nums = re.findall(r"\d+", txt)
                    if nums:
                        return nums[-1]
                except Exception:
                    continue
            return ""

        def extract_post_datetime(page) -> str:
            """
            从主贴作者信息区提取时间:
            <div class="author-info cl"> ... <div class="time">2024-12-11 10:24:50</div> ... </div>
            """
            selectors = [
                "div.author-info.cl div.time",
                "div.author-info div.time",
                "div.time",
            ]
            for sel in selectors:
                try:
                    node = page.query_selector(sel)
                    if not node:
                        continue
                    txt = node.inner_text()
                    if txt is None:
                        continue
                    txt = str(txt).strip()
                    if not txt:
                        continue
                    # 规整：只保留类似 2024-12-11 10:24:50
                    m = re.search(r"\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}:\d{2})?", txt)
                    return m.group(0) if m else txt
                except Exception:
                    continue
            return ""

        if self.post_df is None or self.post_df.empty:
            print("[CMT] 无可爬取数据: post_df为空")
            return

        url_df = self.post_df["post_url"]
        id_df = self.post_df["_id"]

        self.create_webdriver()
        parser = CommentParser()
        commentdb = ExcelHandler(f"comment_{self.symbol}", folder="comments_target")

        request_count = 0
        total = len(url_df)
        buffer_list = []

        for url in url_df:
            try:
                time.sleep(random.uniform(2, 4))
                self.page.goto(url)
                request_count += 1

                _ = self.page.content()
                if risk_check(self.page):
                    print(
                        f"[CMT] 🚨 评论风控触发: idx={self.current_num + 1}/{total} url={url}，立刻关闭浏览器并等待120s重启")
                    _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=1)
                    try:
                        self.browser.close()
                    except Exception:
                        pass
                    time.sleep(120)
                    self.create_webdriver()
                    request_count = 0
                    continue

                print(f"\n[CMT] 已获取评论页: idx={self.current_num + 1}/{total} req={request_count} url={url}")

                if request_count >= 50:
                    print("[CMT] 🔄 达到50次，主动重启浏览器（评论）")
                    _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=10)
                    self.browser.close()
                    time.sleep(120)
                    self.create_webdriver()
                    request_count = 0
                    continue

                post_id = id_df.iloc[self.current_num]

                # 风险标记
                risk_flag = _check_risk_id_flag(url)

                # 主贴正文 + 主贴点赞 + 主贴时间（每次从页面提取并覆盖更新）
                post_newstext = _get_newstext_from_page(self.page)
                post_like_count = get_post_like_count(self.page)
                post_time = extract_post_datetime(self.page)

                print(f"[CMT] newstext获取: len={len(post_newstext)} text={_short(post_newstext, 80)}")
                if post_like_count:
                    print(f"[CMT] post_like_count获取: {post_like_count}")
                if post_time:
                    print(f"[CMT] post_time获取: {post_time}")

                # 仅有 newstext 也输出一行
                if post_newstext:
                    newstext_row = {
                        "post_id": post_id,
                        "comment_url": url,
                        "row_type": "newstext",
                        "post_newstext": post_newstext,
                        "post_like_count": post_like_count,
                        "post_time": post_time,
                        "risk_flag": risk_flag,
                    }
                    buffer_list.append(newstext_row)
                    _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=flush_every)

                # abstract 行（如存在）
                abstract_text = _get_abstract_from_page(self.page)
                if abstract_text:
                    abstract_row = {
                        "post_id": post_id,
                        "comment_url": url,
                        "row_type": "abstract",
                        "abstract": abstract_text,
                        "post_newstext": post_newstext,
                        "post_like_count": post_like_count,
                        "post_time": post_time,
                        "risk_flag": risk_flag,
                    }
                    buffer_list.append(abstract_row)
                    _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=flush_every)
                    print(f"[CMT] abstract获取并写入: len={len(abstract_text)} text={_short(abstract_text, 80)}")

                # 一级评论
                reply_items = self.page.query_selector_all("div.reply_item.cl")
                parsed_count = 0

                for idx, item in enumerate(reply_items, start=1):
                    dic = parser.parse_comment_info(item, post_id)

                    dic["comment_url"] = url
                    dic["post_newstext"] = post_newstext
                    dic["post_like_count"] = post_like_count
                    dic["post_time"] = post_time
                    dic["row_type"] = "comment"
                    dic["risk_flag"] = risk_flag

                    # 覆盖更新时间字段（不再使用旧时间）
                    dic["comment_time"] = post_time
                    dic["time"] = post_time

                    # 一级评论点赞 + 回复数
                    try:
                        reply_count_node = item.query_selector(".replybtn span")
                        dic["reply_count"] = reply_count_node.inner_text().strip() if reply_count_node else ""
                    except Exception:
                        dic["reply_count"] = ""

                    try:
                        like_node = item.query_selector(".likemodule")
                        like_txt = like_node.inner_text().strip() if like_node else ""
                        nums = re.findall(r"\d+", like_txt) if like_txt else []
                        dic["like_count"] = nums[-1] if nums else (like_txt or "")
                    except Exception:
                        dic["like_count"] = ""

                    buffer_list.append(dic)
                    parsed_count += 1

                    user = _short(_safe_get(dic, "user_name", _safe_get(dic, "comment_user", "")), 30)
                    ctime = _safe_get(dic, "comment_time", _safe_get(dic, "time", ""))
                    content = _short(_safe_get(dic, "comment_content", _safe_get(dic, "content", "")), 80)

                    print(
                        f"[CMT] 解析到评论#{parsed_count} (列表序号{idx}) "
                        f"post_id={post_id} url={url} user={user} time={ctime} content={content}"
                    )

                    _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=flush_every)

                    # 二级回复
                    try:
                        sub_reply_items = item.query_selector_all("li.reply_item_l2")
                        if sub_reply_items:
                            for sub_idx, sub in enumerate(sub_reply_items, start=1):
                                sub_dic = {}

                                try:
                                    node = sub.query_selector(".reply_title_span")
                                    sub_dic["reply_content_l2"] = node.inner_text().strip() if node else ""
                                except Exception:
                                    sub_dic["reply_content_l2"] = ""

                                try:
                                    node = sub.query_selector(".reuser_l2_nick a")
                                    sub_dic["reply_user_l2"] = node.inner_text().strip() if node else ""
                                except Exception:
                                    sub_dic["reply_user_l2"] = ""

                                # 覆盖更新时间字段（不再使用旧时间）
                                sub_dic["reply_time_l2"] = post_time

                                try:
                                    node = sub.query_selector(".likemodule")
                                    like_txt_l2 = node.inner_text().strip() if node else ""
                                    nums_l2 = re.findall(r"\d+", like_txt_l2) if like_txt_l2 else []
                                    sub_dic["like_count_l2"] = nums_l2[-1] if nums_l2 else (like_txt_l2 or "")
                                except Exception:
                                    sub_dic["like_count_l2"] = ""

                                sub_dic["post_id"] = post_id
                                sub_dic["comment_url"] = url
                                sub_dic["post_newstext"] = post_newstext
                                sub_dic["post_like_count"] = post_like_count
                                sub_dic["post_time"] = post_time
                                sub_dic["row_type"] = "reply_l2"
                                sub_dic["risk_flag"] = risk_flag

                                buffer_list.append(sub_dic)

                                print(
                                    f"[CMT-L2] 子回复#{sub_idx} "
                                    f"user={sub_dic.get('reply_user_l2', '')} "
                                    f"time={sub_dic.get('reply_time_l2', '')} "
                                    f"content={_short(sub_dic.get('reply_content_l2', ''), 50)}"
                                )

                                _flush_buffer(commentdb, buffer_list, label="[CMT-L2]", flush_every=flush_every)

                    except Exception as e:
                        print(f"[CMT-L2] 子回复解析失败: {e}")

                _ = _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=1)
                self.current_num += 1

            except Exception as e:
                print(f"[CMT] 错误: idx={self.current_num + 1}/{total} url={url} err={e}")
                _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=1)
                try:
                    self.browser.close()
                except Exception:
                    pass
                self.create_webdriver()
                request_count = 0

        _flush_buffer(commentdb, buffer_list, label="[CMT]", flush_every=1)
        self.close_webdriver()


