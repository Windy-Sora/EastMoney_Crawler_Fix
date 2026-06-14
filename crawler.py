import time
import random
import pandas as pd
import os
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from excel_handler import ExcelHandler
from parser import PostParser
from parser import CommentParser


class PostCrawler(object):

    def __init__(self, stock_symbol: str):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.symbol = stock_symbol
        self.start = time.time()  # calculate the time cost

    def create_webdriver(self):
        if not self.playwright:
            self.playwright = sync_playwright().start()

        if self.browser:
            try:
                self.browser.close()
            except:
                pass

        self.browser = self.playwright.chromium.launch(
            headless=False,
            args=["--lang=zh_CN.UTF-8"]
        )

        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Safari/537.36"
        )

        current_dir = os.path.dirname(os.path.abspath(__file__))  # hide the features of crawler
        js_file_path = os.path.join(current_dir, 'stealth.min.js')
        
        self.context.add_init_script(path=js_file_path)
        self.page = self.context.new_page()

    def close_webdriver(self):
        if self.page:
            try: self.page.close()
            except: pass
        if self.context:
            try: self.context.close()
            except: pass
        if self.browser:
            try: self.browser.close()
            except: pass
        if self.playwright:
            try: self.playwright.stop()
            except: pass
            self.playwright = None

    def get_page_num(self):
        self.page.goto(f'http://guba.eastmoney.com/list,{self.symbol},f_1.html')
        page_element = self.page.query_selector('ul.paging > li:nth-child(7) > a > span')
        return int(page_element.inner_text())

    def crawl_post_info(self, page1: int, page2: int):
        self.create_webdriver()
        max_page = self.get_page_num()  # confirm the maximum page number to crawl
        current_page = page1  # start page
        stop_page = min(page2, max_page)  # avoid out of the index

        parser = PostParser()  # must be created out of the 'while', as it contains the function about date
        postdb = ExcelHandler(f'post_{self.symbol}')  # connect the Excel file

        while current_page <= stop_page:  # use 'while' instead of 'for' is crucial for exception handling
            time.sleep(abs(random.normalvariate(0, 0.01)))  # random sleep time
            url = f'http://guba.eastmoney.com/list,{self.symbol},f_{current_page}.html'

            try:
                self.page.goto(url)  # many times our crawler is restricted access (especially after 664 pages)
                dic_list = []
                list_item = self.page.query_selector_all('.listitem')  # includes all posts on one page
                if current_page == 1:
                    list_item = list_item[1:]  # 剔除首页的置顶帖（开户广告hhh）
                for li in list_item:  # get each post respectively
                    dic = parser.parse_post_info(li, context=self.context)
                    if 'guba.eastmoney.com/news' in dic['post_url']:  # other website is different!
                        dic_list.append(dic)
                postdb.insert_many(dic_list)
                print(f'{self.symbol}: 已经成功爬取第 {current_page} 页帖子基本信息，'
                      f'进度 {(current_page - page1 + 1)*100/(stop_page - page1 + 1):.2f}%，保存地址={postdb.file_path}')
                time.sleep(random.uniform(1, 2))
                print("暂停一会，避免风控")# control the crawling speed to avoid being restricted
                current_page += 1

            except Exception as e:
                print(f'{self.symbol}: 第 {current_page} 页出现了错误 {e}')
                time.sleep(0.01)
                self.page.reload()
                self.context.clear_cookies()
                self.browser.close()  # if we don't restart the webdriver, our crawler will be restricted access speed
                self.create_webdriver()  # restart it again!

        end = time.time()
        time_cost = end - self.start  # calculate the time cost
        start_date = postdb.find_last()['post_date']
        end_date = postdb.find_first()['post_date']  # get the post time range
        # end_date = mongodb.find_one({}, {'_id': 0, 'post_date': 1})['post_date']  # first post is hottest not newest
        row_count = postdb.count_documents()
        self.close_webdriver()

        print(f'成功爬取 {self.symbol}股吧共 {stop_page - page1 + 1} 页帖子，总计 {row_count} 条，花费 {time_cost/60:.2f} 分钟')
        print(f'帖子的时间范围从 {start_date} 到 {end_date}')


class CommentCrawler(object):

    def __init__(self, stock_symbol: str):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.symbol = stock_symbol
        self.start = time.time()
        self.post_df = None  # dataframe about the post_url and post_id
        self.current_num = 0

    def create_webdriver(self):
        if not self.playwright:
            self.playwright = sync_playwright().start()

        if self.browser:
            try:
                self.browser.close()
            except:
                pass

        self.browser = self.playwright.chromium.launch(
            headless=False,
            args=["--lang=zh_CN.UTF-8"]
        )

        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Safari/537.36"
        )

        current_dir = os.path.dirname(os.path.abspath(__file__))  # hide the features of crawler
        js_file_path = os.path.join(current_dir, 'stealth.min.js')
        
        self.context.add_init_script(path=js_file_path)
        self.page = self.context.new_page()

    def close_webdriver(self):
        if self.page:
            try: self.page.close()
            except: pass
        if self.context:
            try: self.context.close()
            except: pass
        if self.browser:
            try: self.browser.close()
            except: pass
        if self.playwright:
            try: self.playwright.stop()
            except: pass
            self.playwright = None

    def find_by_date(self, start_date, end_date):
        # get comment urls through date (used for the first crawl)
        """
        :param start_date: '2003-07-21' 字符串格式 ≥
        :param end_date: '2024-07-21' 字符串格式 ≤
        """
        postdb = ExcelHandler(f'post_{self.symbol}')
        time_query = {
            'post_date': {'$gte': start_date, '$lte': end_date},
            'comment_num': {'$ne': 0}  # avoid fetching urls with no comment
        }
        post_info = postdb.find(time_query, {'_id': 1, 'post_url': 1})  # , 'post_date': 1
        self.post_df = pd.DataFrame(post_info)

    def find_by_id(self, start_id: int, end_id: int):
        # get comment urls through post_id (used when crawler is paused accidentally) crawl in batches
        """
        :param start_id: 721 整数 ≥
        :param end_id: 2003 整数 ≤
        """
        postdb = ExcelHandler(f'post_{self.symbol}')
        id_query = {
            '_id': {'$gte': start_id, '$lte': end_id},
            'comment_num': {'$ne': 0}  # avoid fetching urls with no comment
        }
        post_info = postdb.find(id_query, {'_id': 1, 'post_url': 1})  # , 'post_date': 1
        self.post_df = pd.DataFrame(post_info)

    def crawl_comment_info(self):
        url_df = self.post_df['post_url']
        id_df = self.post_df['_id']
        total_num = self.post_df.shape[0]

        self.create_webdriver()
        parser = CommentParser()
        commentdb = ExcelHandler(f'comment_{self.symbol}')

        for url in url_df:
            try:
                time.sleep(abs(random.normalvariate(0.03, 0.01)))  # random sleep time

                try:  # sometimes the website needs to be refreshed (situation comment is loaded unsuccessfully)
                    self.page.goto(url)  # this function may also get timeout exception
                    self.page.wait_for_selector('div.reply_item.cl', timeout=2000)
                except PlaywrightTimeoutError:  # timeout situation
                    self.page.reload()
                    print('------------ refresh ------------')
                finally:
                    reply_items = self.page.query_selector_all('div.allReplyList > div.replylist_content > div.reply_item.cl')  # some have hot reply list avoid fetching twice

                dic_list = []  # as batch insert is more efficient than insert one
                for item in reply_items:
                    dic = parser.parse_comment_info(item, id_df.iloc[self.current_num].item())
                    # save the related post_id
                    dic_list.append(dic)

                    if parser.judge_sub_comment(item):  # means it has sub-comments
                        sub_reply_items = item.query_selector_all('li.reply_item_l2')

                        for subitem in sub_reply_items:
                            dic = parser.parse_comment_info(subitem, id_df.iloc[self.current_num].item(), True)
                            # as it has sub-comments
                            dic_list.append(dic)

                commentdb.insert_many(dic_list)
                self.current_num += 1
                print(f'{self.symbol}: 已成功爬取 {self.current_num} 页评论信息，进度 {self.current_num*100/total_num:.3f}%，保存地址={commentdb.file_path}')
                time.sleep(random.uniform(1, 2))
                print("暂停一会，避免风控")# control the crawling speed to avoid being restricted
            except Exception as e:  # some comment is not allowed to display, just skip it
                self.current_num += 1
                print(f'{self.symbol}: 第 {self.current_num} 页出现了错误 {e} （{url}）')  # maybe the invisible comments
                print(f'应爬取的id范围是 {id_df.iloc[0]} 到 {id_df.iloc[-1]}, id {id_df.iloc[self.current_num - 1]} 出现了错误')
                self.context.clear_cookies()
                self.page.reload()
                self.browser.close()  # restart webdriver if crawler is restricted
                self.create_webdriver()

        end = time.time()
        time_cost = end - self.start
        row_count = commentdb.count_documents()
        self.close_webdriver()
        print(f'成功爬取 {self.symbol}股吧 {self.current_num} 页评论，共 {row_count} 条，花费 {time_cost/60:.2f}分钟')
