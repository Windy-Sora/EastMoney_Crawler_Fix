from playwright.sync_api import sync_playwright
from datetime import datetime
import re
import hashlib


class PostParser(object):

    def __init__(self):
        self.year = None
        self.month = 13
        self.id = 0

    @staticmethod
    def parse_post_title(html):
        title_element = html.query_selector('td:nth-child(3) > div')
        return title_element.inner_text() if title_element else ""

    @staticmethod
    def parse_post_view(html):
        view_element = html.query_selector('td > div')
        return view_element.inner_text() if view_element else ""  # stay as str structure! as character like '万' exist

    @staticmethod
    def parse_comment_num(html):
        num_element = html.query_selector('td:nth-child(2) > div')
        if not num_element:
            return 0
        text = num_element.inner_text()
        try:
            comment_num = int(text)  # be converted to int
        except:
            comment_num = int(float(text[:-1]) * 10000)  # 有时评论个数会过'万'
        return comment_num

    @staticmethod
    def parse_post_url(html):
        url_element = html.query_selector('td:nth-child(3) > div > a')
        return url_element.get_attribute('href') if url_element else ""

    @staticmethod
    def remove_char(date_str):
        # 使用正则表达式去掉所有汉字字符（处理日期中包含“修改”字符的情况）
        cleaned_str = re.sub(r'[^\d\s:-]', '', date_str)
        return cleaned_str.strip()

    def get_post_year(self, html, context=None):
        post_url = self.parse_post_url(html)

        def _fetch_year(page_obj):
            if 'guba.eastmoney.com' in post_url:  # 这是绝大部分的普通帖子
                page_obj.goto(post_url)
                date_element = page_obj.query_selector('div.newsauthor > div.author-info.cl > div.time')
                date_str = date_element.inner_text() if date_element else ""
                if date_str:
                    self.year = int(self.remove_char(date_str)[:4])
                else:
                    self.year = datetime.now().year
            elif 'caifuhao.eastmoney.com' in post_url:  # 有些热榜帖子会占据第一位，对于这种情况要特殊处理
                page_obj.goto(post_url)
                date_element = page_obj.query_selector('div.article.page-article > div.article-head > div.article-meta > span.txt')
                date_str = date_element.inner_text() if date_element else ""
                if date_str:
                    self.year = int(self.remove_char(date_str)[:4])
                else:
                    self.year = datetime.now().year
            else:
                self.year = datetime.now().year

        if context:
            page = context.new_page()
            try:
                _fetch_year(page)
            finally:
                page.close()
        else:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page()
                try:
                    _fetch_year(page)
                finally:
                    browser.close()


    @staticmethod
    def judge_post_date(html):  # eastmoney has several fucking inaccurate display dates
        try:
            judge_element = html.query_selector('td:nth-child(3) > div > span')
            if judge_element and judge_element.inner_text() == '问董秘':  # is not None
                return False
        except:
            pass
        return True

    def parse_post_date(self, html, context=None):
        try:
            time_element = html.query_selector('div.update.pub_time')
            if not time_element:
                return None, None
            time_str = time_element.inner_text()
            month, day = map(int, time_str.split(' ')[0].split('-'))
        except Exception as e:  # some post is different, just ignore it (very seldom)
            print('Fail to find the date of the post.', '\n', '{}'.format(e))
            return None, None

        if self.judge_post_date(html):
            if self.month < month == 12:
                self.year -= 1
            self.month = month

        if self.year is None:  # get the post year through exact post_url
            self.get_post_year(html, context)

        date = f'{self.year}-{month:02d}-{day:02d}'
        time = time_str.split(' ')[1]
        return date, time

    @staticmethod
    def parse_post_author(html):
        author_element = html.query_selector('td:nth-child(4) > div')
        return author_element.inner_text() if author_element else ""

    def parse_post_info(self, html, context=None):
        title = self.parse_post_title(html)
        view = self.parse_post_view(html)
        num = self.parse_comment_num(html)
        url = self.parse_post_url(html)
        date, time = self.parse_post_date(html, context)
        author = self.parse_post_author(html)
        m = re.search(r'news,[^,]+,(\d+)\.html', url)
        _id = int(m.group(1)) if m else int(hashlib.md5(url.encode()).hexdigest()[:16], 16)
        post_info = {
            '_id': _id,
            'post_title': title,
            'post_view': view,
            'comment_num': num,
            'post_url': url,
            'post_date': date,
            'post_time': time,
            'post_author': author
        }
        return post_info


class CommentParser(object):

    @staticmethod
    def judge_sub_comment(html):  # identify whether it has sub-comments
        sub = html.query_selector_all('ul.replyListL2')  
        return bool(sub)  # if not null return True, vice versa, return False

    @staticmethod
    def parse_comment_content(html, sub_bool):
        if sub_bool:  # situation to deal with sub-comments
            content_element = html.query_selector('div.reply_title > span')
        else:
            content_element = html.query_selector('div.recont_right.fl > div.reply_title > span')
        return content_element.inner_text() if content_element else ""

    @staticmethod
    def parse_comment_like(html, sub_bool):
        if sub_bool:  # situation to deal with sub-comments
            like_element = html.query_selector('span.likemodule')
        else:
            like_element = html.query_selector('ul.bottomright > li:nth-child(4) > span')

        if not like_element:
            return 0
            
        text = like_element.inner_text()
        if text == '点赞':  # website display text instead of '0'
            return 0
        else:
            try:
                return int(text)
            except:
                return 0

    @staticmethod
    def parse_comment_date(html, sub_bool):
        if sub_bool:  # situation to deal with sub-comments
            date_element = html.query_selector('span.pubtime')
        else:
            date_element = html.query_selector('div.publishtime > span.pubtime')
            
        if not date_element:
            return "", ""
            
        date_str = date_element.inner_text()
        parts = date_str.split(' ')
        if len(parts) >= 2:
            date = parts[0]
            time = parts[1][:5]
        else:
            date = date_str
            time = ""
        return date, time

    def parse_comment_info(self, html, post_id, sub_bool: bool = False):  # sub_pool is used to distinguish sub-comments
        content = self.parse_comment_content(html, sub_bool)
        like = self.parse_comment_like(html, sub_bool)
        date, time = self.parse_comment_date(html, sub_bool)
        whether_subcomment = int(sub_bool)  # '1' means it is sub-comment, '0' means it is not
        comment_info = {
            'post_id': post_id,
            'comment_content': content,
            'comment_like': like,
            'comment_date': date,
            'comment_time': time,
            'sub_comment': whether_subcomment,
        }
        return comment_info
